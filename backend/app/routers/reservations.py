import uuid
from collections.abc import Awaitable

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import DealStatus, Reservation, Role, User
from app.reservations import ReservationError, cancel, expire_due, release, reserve, sell
from app.routers.deals import get_deal_or_404, get_visible_deal_or_404
from app.schemas import ReservationActionOut

router = APIRouter(prefix="/deals", tags=["reservations"])

investor_only = require_roles(Role.investor)
operator_only = require_roles(Role.operator)


def _error(err: ReservationError) -> JSONResponse:
    body: dict[str, str] = {"detail": err.code}
    if err.retry_after is not None:
        body["retry_after"] = err.retry_after.isoformat()
    return JSONResponse(body, status_code=err.status_code)


async def _action(db: AsyncSession, outcome: Awaitable[Reservation], status_code: int) -> Response:
    try:
        reservation = await outcome
    except ReservationError as err:
        return _error(err)
    deal = await get_deal_or_404(db, reservation.deal_id)
    await db.refresh(deal, ["status"])
    body = ReservationActionOut(
        deal_id=reservation.deal_id,
        status=deal.status,
        reservation_status=reservation.status,
        expires_at=reservation.expires_at,
        ended_at=reservation.ended_at,
    )
    return JSONResponse(body.model_dump(mode="json"), status_code=status_code)


@router.post("/{deal_id}/reservation", status_code=201, response_model=ReservationActionOut)
async def reserve_deal(
    deal_id: uuid.UUID,
    investor: User = Depends(investor_only),
    db: AsyncSession = Depends(get_session),
) -> Response:
    await expire_due(db)
    deal = await get_visible_deal_or_404(db, deal_id, investor)
    try:
        reserved = await reserve(db, deal, investor)
    except ReservationError as err:
        return _error(err)
    reservation = reserved.reservation
    body = ReservationActionOut(
        deal_id=reservation.deal_id,
        status=DealStatus.reserved,
        reservation_status=reservation.status,
        expires_at=reservation.expires_at,
        ended_at=reservation.ended_at,
        checkout_url=reserved.checkout_url,
    )
    return JSONResponse(body.model_dump(mode="json"), status_code=201 if reserved.created else 200)


@router.delete("/{deal_id}/reservation", status_code=204)
async def cancel_reservation(
    deal_id: uuid.UUID,
    investor: User = Depends(investor_only),
    db: AsyncSession = Depends(get_session),
) -> Response:
    await expire_due(db)
    try:
        await cancel(db, deal_id, investor)
    except ReservationError as err:
        return _error(err)
    return Response(status_code=204)


@router.post("/{deal_id}/reservation/release", response_model=ReservationActionOut)
async def release_reservation(
    deal_id: uuid.UUID,
    _: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> Response:
    await expire_due(db)
    await get_deal_or_404(db, deal_id)
    return await _action(db, release(db, deal_id), 200)


@router.post("/{deal_id}/sell", response_model=ReservationActionOut)
async def sell_deal(
    deal_id: uuid.UUID,
    _: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> Response:
    await expire_due(db)
    await get_deal_or_404(db, deal_id)
    return await _action(db, sell(db, deal_id), 200)
