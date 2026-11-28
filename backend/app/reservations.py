import uuid
from datetime import datetime, timedelta

from sqlalchemy import exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Deal, DealStatus, Reservation, ReservationStatus, User

RESERVATION_WINDOW = timedelta(hours=72)
RESERVE_COOLDOWN = timedelta(hours=24)


def reservation_expires_at(created_at: datetime) -> datetime:
    return created_at + RESERVATION_WINDOW


def cooldown_ends_at(last_ended_at: datetime) -> datetime:
    return last_ended_at + RESERVE_COOLDOWN


def reserve_rejection(
    deal_status: DealStatus,
    investor_has_active: bool,
    cooldown_until: datetime | None,
    now: datetime,
) -> str | None:
    """Why an investor may not reserve right now, or None. Checks run in contract order."""
    if deal_status != DealStatus.available:
        return "deal_not_available"
    if investor_has_active:
        return "already_reserving"
    if cooldown_until is not None and now < cooldown_until:
        return "cooldown"
    return None


class ReservationError(Exception):
    def __init__(self, status_code: int, code: str, retry_after: datetime | None = None) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.retry_after = retry_after


async def expire_due(db: AsyncSession) -> None:
    """Expire active reservations whose window has passed and free their deals (lazy expiry)."""
    expired_deal_ids = list(
        await db.scalars(
            update(Reservation)
            .where(Reservation.status == ReservationStatus.active, Reservation.expires_at <= func.now())
            .values(status=ReservationStatus.expired, ended_at=Reservation.expires_at)
            .returning(Reservation.deal_id)
            .execution_options(synchronize_session=False)
        )
    )
    if expired_deal_ids:
        await _free_deals(db, expired_deal_ids)
    await db.commit()


async def _free_deals(db: AsyncSession, deal_ids: list[uuid.UUID]) -> None:
    await db.execute(
        update(Deal)
        .where(Deal.id.in_(deal_ids), Deal.status == DealStatus.reserved)
        .values(status=DealStatus.available, updated_at=func.now())
        .execution_options(synchronize_session=False)
    )


async def _active_for_update(db: AsyncSession, deal_id: uuid.UUID) -> Reservation | None:
    return await db.scalar(
        select(Reservation)
        .where(Reservation.deal_id == deal_id, Reservation.status == ReservationStatus.active)
        .with_for_update(of=Reservation)
    )


async def reserve(db: AsyncSession, deal: Deal, investor: User) -> Reservation:
    now = await db.scalar(select(func.now()))
    assert now is not None
    has_active = await db.scalar(
        select(
            exists().where(
                Reservation.investor_id == investor.id, Reservation.status == ReservationStatus.active
            )
        )
    )
    last_ended = await db.scalar(
        select(func.max(Reservation.ended_at)).where(
            Reservation.investor_id == investor.id,
            Reservation.deal_id == deal.id,
            Reservation.status.in_([ReservationStatus.expired, ReservationStatus.cancelled]),
        )
    )
    cooldown_until = cooldown_ends_at(last_ended) if last_ended is not None else None
    rejection = reserve_rejection(deal.status, bool(has_active), cooldown_until, now)
    if rejection is not None:
        raise ReservationError(409, rejection, cooldown_until if rejection == "cooldown" else None)

    # The conditional update serialises competing reservers on the deal row.
    locked = await db.scalar(
        update(Deal)
        .where(Deal.id == deal.id, Deal.status == DealStatus.available)
        .values(status=DealStatus.reserved, updated_at=func.now())
        .returning(Deal.id)
        .execution_options(synchronize_session=False)
    )
    if locked is None:
        await db.rollback()
        raise ReservationError(409, "deal_not_available")
    reservation = Reservation(
        deal_id=deal.id,
        investor_id=investor.id,
        created_at=now,
        expires_at=reservation_expires_at(now),
    )
    db.add(reservation)
    try:
        await db.flush()
    except IntegrityError:
        # Only the partial unique indexes can fail here; the investor one is the realistic race.
        await db.rollback()
        raise ReservationError(409, "already_reserving") from None
    await db.commit()
    return reservation


async def _end(
    db: AsyncSession, reservation: Reservation, status: ReservationStatus, deal_status: DealStatus
) -> Reservation:
    reservation.status = status
    reservation.ended_at = await db.scalar(select(func.now()))
    await db.execute(
        update(Deal)
        .where(Deal.id == reservation.deal_id, Deal.status == DealStatus.reserved)
        .values(status=deal_status, updated_at=func.now())
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return reservation


async def cancel(db: AsyncSession, deal_id: uuid.UUID, investor: User) -> Reservation:
    reservation = await _active_for_update(db, deal_id)
    if reservation is None or reservation.investor_id != investor.id:
        raise ReservationError(404, "reservation_not_found")
    return await _end(db, reservation, ReservationStatus.cancelled, DealStatus.available)


async def release(db: AsyncSession, deal_id: uuid.UUID) -> Reservation:
    reservation = await _active_for_update(db, deal_id)
    if reservation is None:
        raise ReservationError(409, "no_active_reservation")
    return await _end(db, reservation, ReservationStatus.released, DealStatus.available)


async def sell(db: AsyncSession, deal_id: uuid.UUID) -> Reservation:
    reservation = await _active_for_update(db, deal_id)
    if reservation is None:
        raise ReservationError(409, "no_active_reservation")
    return await _end(db, reservation, ReservationStatus.completed, DealStatus.sold)
