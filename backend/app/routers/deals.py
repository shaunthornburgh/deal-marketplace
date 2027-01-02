import logging
import shutil
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.analysis_pdf import build_analysis_pdf
from app.db import get_session
from app.deals import (
    IMAGE_EXTENSIONS,
    MAX_PHOTO_BYTES,
    MAX_PHOTOS_PER_DEAL,
    PERMITTED_DEVELOPMENT,
    deal_filter_conditions,
    deal_upload_dir,
    detect_image_type,
    photo_path,
)
from app.deps import get_current_user, require_roles
from app.models import Deal, DealPhoto, DealStatus, Role, User
from app.recommendations import recommendations_for
from app.reservations import expire_due
from app.security import now
from app.schemas import (
    DealAnalysis,
    DealDetailOut,
    DealFilters,
    DealIn,
    DealOut,
    DealPatch,
    DealPhotoOut,
    DealRecommendationOut,
    DealReservationOut,
    ReserverOut,
    check_pd_subtype,
)
from app.visibility import deal_visible, viewer_criteria

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/deals", tags=["deals"])

operator_only = require_roles(Role.operator)


def deal_not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="deal_not_found")


def _reservation_out(deal: Deal, viewer: User) -> DealReservationOut | None:
    reservation = deal.active_reservation
    if reservation is None:
        return None
    return DealReservationOut(
        status=reservation.status,
        expires_at=reservation.expires_at,
        is_mine=reservation.investor_id == viewer.id,
        reserved_by=(
            ReserverOut.model_validate(reservation.investor) if viewer.role == Role.operator else None
        ),
    )


def to_deal_out(deal: Deal, viewer: User, recommendation: DealRecommendationOut | None = None) -> DealOut:
    include_source = viewer.role == Role.operator
    return DealOut(
        id=deal.id,
        title=deal.title,
        price_pence=deal.price_pence,
        yield_pct=deal.yield_pct,
        origin=deal.origin,
        analysis_summary=deal.analysis_summary,
        status=deal.status,
        property_type_tags=deal.property_type_tags,
        pd_subtype=deal.pd_subtype,
        outcode=deal.outcode,
        source_reference=deal.source_reference if include_source else None,
        photos=[
            DealPhotoOut(
                id=photo.id,
                url=f"/deals/{deal.id}/photos/{photo.id}",
                content_type=photo.content_type,
            )
            for photo in deal.photos
        ],
        reservation=_reservation_out(deal, viewer),
        recommendation=recommendation,
        created_at=deal.created_at,
        updated_at=deal.updated_at,
    )


async def get_deal_or_404(db: AsyncSession, deal_id: uuid.UUID) -> Deal:
    deal = await db.get(Deal, deal_id)
    if deal is None:
        raise deal_not_found()
    return deal


async def get_visible_deal_or_404(db: AsyncSession, deal_id: uuid.UUID, user: User) -> Deal:
    """Like get_deal_or_404, but a deal outside the viewer's scope is reported as missing."""
    deal = await get_deal_or_404(db, deal_id)
    criteria = await viewer_criteria(db, user)
    if criteria is not None and not deal_visible(criteria, deal):
        raise deal_not_found()
    return deal


@router.get("", response_model=list[DealOut])
async def list_deals(
    filters: Annotated[DealFilters, Query()],
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> list[DealOut]:
    query = (
        select(Deal)
        .where(*deal_filter_conditions(filters))
        .order_by(Deal.created_at.desc(), Deal.id)
    )
    await expire_due(db)
    criteria = await viewer_criteria(db, user)
    recommended = await recommendations_for(db, user)
    return [
        to_deal_out(deal, user, recommended.get(deal.id))
        for deal in await db.scalars(query)
        if criteria is None or deal_visible(criteria, deal)
    ]


@router.get("/{deal_id}", response_model=DealDetailOut)
async def get_deal(
    deal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> DealDetailOut:
    await expire_due(db)
    deal = await get_visible_deal_or_404(db, deal_id, user)
    recommended = await recommendations_for(db, user, [deal.id])
    out = to_deal_out(deal, user, recommended.get(deal.id))
    analysis = DealAnalysis.model_validate(deal.analysis) if deal.analysis is not None else None
    return DealDetailOut(**out.model_dump(), analysis=analysis)


@router.post("", status_code=201, response_model=DealOut)
async def create_deal(
    payload: DealIn,
    operator: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> DealOut:
    deal = Deal(**payload.model_dump(), created_by_id=operator.id)
    db.add(deal)
    await db.commit()
    await db.refresh(deal)
    await db.refresh(deal, ["active_reservation", "photos"])
    return to_deal_out(deal, operator)


@router.patch("/{deal_id}", response_model=DealOut)
async def update_deal(
    deal_id: uuid.UUID,
    payload: DealPatch,
    operator: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> DealOut:
    await expire_due(db)
    deal = await get_deal_or_404(db, deal_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(deal, field, value)
    # Feature 14: PD deals need a subtype when saved, and dropping PD drops the subtype.
    if PERMITTED_DEVELOPMENT not in deal.property_type_tags and "pd_subtype" not in changes:
        deal.pd_subtype = None
    try:
        check_pd_subtype(deal.property_type_tags, deal.pd_subtype, required=True)
    except ValueError as err:
        await db.rollback()
        raise HTTPException(
            status_code=422, detail=[{"loc": ["body", "pd_subtype"], "msg": str(err), "type": "value_error"}]
        ) from None
    deal.updated_at = func.now()
    try:
        await db.commit()
    except IntegrityError as err:
        await db.rollback()
        if "uq_deals_agent_source_reference" not in str(err.orig):
            raise
        # Only agent deals have unique source references (F-29); answer as a field error.
        raise HTTPException(
            status_code=422,
            detail=[{"loc": ["body", "source_reference"], "msg": "Another agent deal uses this source reference.", "type": "duplicate_source_reference"}],
        ) from None
    await db.refresh(deal)
    await db.refresh(deal, ["active_reservation", "photos"])
    return to_deal_out(deal, operator)


@router.delete("/{deal_id}", status_code=204)
async def delete_deal(
    deal_id: uuid.UUID,
    _: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> None:
    await expire_due(db)
    # Lock the row so a concurrent reserve (a conditional UPDATE on the same row) either
    # finishes first and makes us refuse, or waits and then finds the deal gone (F-14).
    deal = await db.scalar(
        select(Deal)
        .where(Deal.id == deal_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if deal is None:
        raise deal_not_found()
    if deal.status != DealStatus.available:
        raise HTTPException(status_code=409, detail="deal_locked")
    await db.delete(deal)
    await db.commit()
    await run_in_threadpool(_remove_tree, deal_upload_dir(deal_id))


def _write_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _remove_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.exception("Failed to remove photo file %s", path)


def _remove_tree(path: Path) -> None:
    try:
        shutil.rmtree(path)
    except FileNotFoundError:
        pass
    except OSError:
        logger.exception("Failed to remove photo directory %s", path)


async def _read_limited(file: UploadFile) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > MAX_PHOTO_BYTES:
            raise HTTPException(status_code=413, detail="file_too_large")
        chunks.append(chunk)
    return b"".join(chunks)


async def _get_photo_or_404(
    db: AsyncSession, deal_id: uuid.UUID, photo_id: uuid.UUID
) -> DealPhoto:
    photo = await db.get(DealPhoto, photo_id)
    if photo is None or photo.deal_id != deal_id:
        raise HTTPException(status_code=404, detail="photo_not_found")
    return photo


@router.post("/{deal_id}/photos", status_code=201, response_model=DealPhotoOut)
async def upload_photo(
    deal_id: uuid.UUID,
    file: UploadFile,
    _: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> DealPhotoOut:
    deal = await get_deal_or_404(db, deal_id)
    if len(deal.photos) >= MAX_PHOTOS_PER_DEAL:
        raise HTTPException(status_code=409, detail="too_many_photos")
    data = await _read_limited(file)
    content_type = detect_image_type(data[:16])
    if content_type is None:
        raise HTTPException(status_code=415, detail="unsupported_image")

    photo = DealPhoto(
        id=uuid.uuid4(), deal_id=deal_id, content_type=content_type, filename=""
    )
    photo.filename = f"{photo.id}.{IMAGE_EXTENSIONS[content_type]}"
    path = photo_path(deal_id, photo.filename)
    await run_in_threadpool(_write_file, path, data)
    try:
        db.add(photo)
        await db.commit()
    except Exception:
        await run_in_threadpool(_remove_file, path)
        raise
    return DealPhotoOut(
        id=photo.id, url=f"/deals/{deal_id}/photos/{photo.id}", content_type=content_type
    )


def _read_file(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


@router.get("/{deal_id}/analysis.pdf", response_class=Response)
async def get_analysis_pdf(
    deal_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> Response:
    """Feature 20: the deal and its structured analysis as a PDF, built per request."""
    deal = await get_visible_deal_or_404(db, deal_id, user)
    if deal.analysis is None:
        raise HTTPException(status_code=404, detail="analysis_not_found")
    analysis = DealAnalysis.model_validate(deal.analysis)
    photo = None
    if deal.photos:
        first = deal.photos[0]
        data = await run_in_threadpool(_read_file, photo_path(deal.id, first.filename))
        if data is None:
            logger.error("Photo file missing for %s; analysis PDF built without it", first.id)
        else:
            photo = (data, first.content_type)
    pdf = await run_in_threadpool(build_analysis_pdf, deal, analysis, photo, now())
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="deal-{deal.id}-analysis.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{deal_id}/photos/{photo_id}")
async def get_photo(
    deal_id: uuid.UUID,
    photo_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
) -> FileResponse:
    try:
        await get_visible_deal_or_404(db, deal_id, user)
    except HTTPException:
        raise HTTPException(status_code=404, detail="photo_not_found") from None
    photo = await _get_photo_or_404(db, deal_id, photo_id)
    path = photo_path(deal_id, photo.filename)
    if not await run_in_threadpool(path.is_file):
        logger.error("Photo file missing for %s", photo.id)
        raise HTTPException(status_code=404, detail="photo_not_found")
    return FileResponse(
        path,
        media_type=photo.content_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.delete("/{deal_id}/photos/{photo_id}", status_code=204)
async def delete_photo(
    deal_id: uuid.UUID,
    photo_id: uuid.UUID,
    _: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> None:
    photo = await _get_photo_or_404(db, deal_id, photo_id)
    path = photo_path(deal_id, photo.filename)
    await db.delete(photo)
    await db.commit()
    await run_in_threadpool(_remove_file, path)
