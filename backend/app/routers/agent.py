"""Agent publish flow (feature 13): the Grok bot agents push qualified deals in.

Authenticated only by the shared key in X-API-Key; there is no user, session or cookie.
"""
import hmac
import logging
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.db import get_session
from app.deals import IMAGE_EXTENSIONS, deal_upload_dir, photo_path
from app.models import Deal, DealOrigin, DealPhoto, DealStatus
from app.photo_fetch import PhotoFetchError, fetch_photo
from app.schemas import AgentDealIn, AgentDealOut

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent", tags=["agent"])


def require_agent_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = settings.agent_api_key
    if not expected:
        raise HTTPException(status_code=503, detail="agents_not_configured")
    if x_api_key is None or not hmac.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="invalid_api_key")


async def _existing(db: AsyncSession, source_reference: str) -> uuid.UUID | None:
    return await db.scalar(
        select(Deal.id).where(Deal.origin == DealOrigin.agent, Deal.source_reference == source_reference)
    )


def _duplicate(deal_id: uuid.UUID | None) -> JSONResponse:
    return JSONResponse(
        {"detail": "duplicate_source_reference", "deal_id": str(deal_id) if deal_id else None}, status_code=409
    )


def _write_files(files: list[tuple[Path, bytes]]) -> None:
    for path, data in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _remove_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


@router.post("/deals", status_code=201, response_model=AgentDealOut, dependencies=[Depends(require_agent_key)])
async def push_deal(payload: AgentDealIn, db: AsyncSession = Depends(get_session)):
    existing = await _existing(db, payload.source_reference)
    if existing is not None:
        return _duplicate(existing)
    # Release the connection before the slow downloads (F-30); the unique index still catches races.
    await db.rollback()

    # Download everything first: a failed photo creates nothing.
    photos: list[tuple[bytes, str]] = []
    for index, url in enumerate(payload.photo_urls):
        try:
            photos.append(await fetch_photo(url))
        except PhotoFetchError as err:
            return JSONResponse(
                {"detail": "photo_failed", "index": index, "url": url, "reason": err.reason}, status_code=422
            )

    deal = Deal(
        id=uuid.uuid4(),
        title=payload.title,
        price_pence=payload.price_pence,
        yield_pct=payload.yield_pct,
        property_type_tags=payload.property_types,
        pd_subtype=payload.pd_subtype,
        outcode=payload.outcode,
        analysis_summary=payload.analysis_summary,
        analysis=payload.analysis.model_dump() if payload.analysis is not None else None,
        source_reference=payload.source_reference,
        origin=DealOrigin.agent,
        created_by_id=None,
        status=DealStatus.available,
    )
    files: list[tuple[Path, bytes]] = []
    db.add(deal)
    for data, content_type in photos:
        photo_id = uuid.uuid4()
        filename = f"{photo_id}.{IMAGE_EXTENSIONS[content_type]}"
        db.add(DealPhoto(id=photo_id, deal_id=deal.id, content_type=content_type, filename=filename))
        files.append((photo_path(deal.id, filename), data))

    try:
        await db.flush()  # A concurrent push with the same reference fails here, before any file is written.
        await run_in_threadpool(_write_files, files)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        await run_in_threadpool(_remove_dir, deal_upload_dir(deal.id))
        return _duplicate(await _existing(db, payload.source_reference))
    except Exception:
        await db.rollback()
        await run_in_threadpool(_remove_dir, deal_upload_dir(deal.id))
        raise
    logger.info("Agent pushed deal %s (%d photos)", deal.id, len(files))
    return AgentDealOut(deal_id=deal.id, url=f"{settings.frontend_base_url}/deals/{deal.id}")
