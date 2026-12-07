import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import payments
from app.models import (
    HOLDING_STATUSES,
    Deal,
    DealStatus,
    DepositStatus,
    Reservation,
    ReservationStatus,
    User,
)
from app.payments import DepositCaptured, PaymentError, PaymentUnavailable

logger = logging.getLogger(__name__)

RESERVATION_WINDOW = timedelta(hours=72)
RESERVE_COOLDOWN = timedelta(hours=24)
# How long a deal is held while the investor pays on Stripe. Stripe keeps a Checkout Session open
# for at least 30 minutes, so the session (CHECKOUT_WINDOW) always closes before the hold does.
PENDING_WINDOW = timedelta(minutes=35)
CHECKOUT_WINDOW = timedelta(minutes=31)
# Reservations that have ended; a deposit still held on one of these must be voided.
ENDED_STATUSES = (
    ReservationStatus.expired,
    ReservationStatus.cancelled,
    ReservationStatus.released,
    ReservationStatus.abandoned,
)
RELEASE_BATCH = 20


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


def _provider_error() -> ReservationError:
    return ReservationError(502, "payment_provider_error")


async def _now(db: AsyncSession) -> datetime:
    now = await db.scalar(select(func.now()))
    assert now is not None
    return now


async def expire_due(db: AsyncSession) -> None:
    """Lazy expiry: end reservations past their window, free their deals, then void any held deposit."""
    freed: list[uuid.UUID] = []
    for status, ended_as in (
        (ReservationStatus.active, ReservationStatus.expired),
        (ReservationStatus.pending, ReservationStatus.abandoned),
    ):
        freed += await db.scalars(
            update(Reservation)
            .where(Reservation.status == status, Reservation.expires_at <= func.now())
            .values(status=ended_as, ended_at=Reservation.expires_at)
            .returning(Reservation.deal_id)
            .execution_options(synchronize_session=False)
        )
    if freed:
        await _free_deals(db, freed)
    await db.commit()
    await release_deposits(db)


async def _free_deals(db: AsyncSession, deal_ids: list[uuid.UUID]) -> None:
    await db.execute(
        update(Deal)
        .where(Deal.id.in_(deal_ids), Deal.status == DealStatus.reserved)
        .values(status=DealStatus.available, updated_at=func.now())
        .execution_options(synchronize_session=False)
    )


async def release_deposits(db: AsyncSession) -> None:
    """Void card holds still held on ended reservations. Each row is tried on its own, so one
    that cannot be voided never blocks the rest (F-23). Failures stay `held` and are retried by
    the next sweep; Stripe also drops uncaptured holds by itself after 7 days."""
    due = list(
        await db.scalars(
            select(Reservation)
            .where(Reservation.status.in_(ENDED_STATUSES), Reservation.deposit_status == DepositStatus.held)
            .order_by(Reservation.ended_at)
            .limit(RELEASE_BATCH)
            .with_for_update(of=Reservation, skip_locked=True)
        )
    )
    for reservation in due:
        assert reservation.stripe_payment_intent_id is not None
        try:
            await payments.void(reservation.stripe_payment_intent_id)
        except DepositCaptured:
            logger.error(
                "Deposit for ended reservation %s was already captured; refund it in Stripe", reservation.id
            )
            reservation.deposit_status = DepositStatus.captured
            continue
        except PaymentUnavailable as err:
            logger.warning("Stripe unreachable while voiding deposits: %s", err)
            break  # Leave the rest for the next sweep rather than wait on each timeout.
        except PaymentError as err:
            logger.warning("Could not void deposit for reservation %s: %s", reservation.id, err)
            continue
        reservation.deposit_status = DepositStatus.released
    await db.commit()


async def _active_for_update(db: AsyncSession, deal_id: uuid.UUID) -> Reservation | None:
    return await db.scalar(
        select(Reservation)
        .where(Reservation.deal_id == deal_id, Reservation.status == ReservationStatus.active)
        .with_for_update(of=Reservation)
    )


async def _holding_for_update(db: AsyncSession, deal_id: uuid.UUID) -> Reservation | None:
    return await db.scalar(
        select(Reservation)
        .where(Reservation.deal_id == deal_id, Reservation.status.in_(HOLDING_STATUSES))
        .with_for_update(of=Reservation)
    )


@dataclass
class Reserved:
    reservation: Reservation
    checkout_url: str
    created: bool


async def reserve(db: AsyncSession, deal: Deal, investor: User) -> Reserved:
    """Hold the deal for the investor while they place the deposit hold on Stripe Checkout."""
    if not payments.payments_configured():
        raise ReservationError(503, "payments_unavailable")
    now = await _now(db)
    deal_status = deal.status

    own_pending = await db.scalar(
        select(Reservation)
        .where(
            Reservation.deal_id == deal.id,
            Reservation.investor_id == investor.id,
            Reservation.status == ReservationStatus.pending,
        )
        .with_for_update(of=Reservation)
    )
    if own_pending is not None:
        assert own_pending.stripe_checkout_session_id is not None
        try:
            url = await payments.checkout_url(own_pending.stripe_checkout_session_id, deal.id)
        except PaymentError:
            await db.rollback()
            raise _provider_error() from None
        if url is not None:
            await db.commit()
            return Reserved(own_pending, url, created=False)
        # The session expired before its webhook arrived: abandon it and start afresh.
        await _end(db, own_pending, ReservationStatus.abandoned, DealStatus.available, now)
        deal_status = DealStatus.available

    has_active = await db.scalar(
        select(
            exists().where(
                Reservation.investor_id == investor.id, Reservation.status.in_(HOLDING_STATUSES)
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
    rejection = reserve_rejection(deal_status, bool(has_active), cooldown_until, now)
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
        status=ReservationStatus.pending,
        deposit_status=DepositStatus.pending,
        created_at=now,
        expires_at=now + PENDING_WINDOW,
    )
    db.add(reservation)
    try:
        await db.flush()
    except IntegrityError:
        # Only the partial unique indexes can fail here; the investor one is the realistic race.
        await db.rollback()
        raise ReservationError(409, "already_reserving") from None
    try:
        session_id, url = await payments.create_checkout(
            reservation.id, deal.id, deal.title, now + CHECKOUT_WINDOW
        )
    except PaymentError:
        await db.rollback()
        raise _provider_error() from None
    reservation.stripe_checkout_session_id = session_id
    await db.commit()
    return Reserved(reservation, url, created=True)


async def _end(
    db: AsyncSession,
    reservation: Reservation,
    status: ReservationStatus,
    deal_status: DealStatus,
    ended_at: datetime | None = None,
) -> Reservation:
    reservation.status = status
    reservation.ended_at = ended_at or await _now(db)
    await db.execute(
        update(Deal)
        .where(Deal.id == reservation.deal_id, Deal.status == DealStatus.reserved)
        .values(status=deal_status, updated_at=func.now())
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return reservation


async def cancel(db: AsyncSession, deal_id: uuid.UUID, investor: User) -> Reservation:
    reservation = await _holding_for_update(db, deal_id)
    if reservation is None or reservation.investor_id != investor.id:
        raise ReservationError(404, "reservation_not_found")
    if reservation.status == ReservationStatus.pending:
        # Stopping before paying is not a held reservation, so no cooldown follows.
        session_id = reservation.stripe_checkout_session_id
        await _end(db, reservation, ReservationStatus.abandoned, DealStatus.available)
        if session_id is not None:
            await payments.expire_checkout(session_id)
        return reservation
    await _end(db, reservation, ReservationStatus.cancelled, DealStatus.available)
    await release_deposits(db)
    return reservation


async def release(db: AsyncSession, deal_id: uuid.UUID) -> Reservation:
    reservation = await _active_for_update(db, deal_id)
    if reservation is None:
        raise ReservationError(409, "no_active_reservation")
    await _end(db, reservation, ReservationStatus.released, DealStatus.available)
    await release_deposits(db)
    return reservation


async def sell(db: AsyncSession, deal_id: uuid.UUID) -> Reservation:
    reservation = await _active_for_update(db, deal_id)
    if reservation is None:
        raise ReservationError(409, "no_active_reservation")
    if reservation.deposit_status == DepositStatus.held:
        assert reservation.stripe_payment_intent_id is not None
        try:
            await payments.capture(reservation.stripe_payment_intent_id)
        except PaymentError:
            await db.rollback()
            raise _provider_error() from None
        reservation.deposit_status = DepositStatus.captured
    return await _end(db, reservation, ReservationStatus.completed, DealStatus.sold)


async def _by_session_for_update(db: AsyncSession, session_id: str) -> Reservation | None:
    return await db.scalar(
        select(Reservation)
        .where(Reservation.stripe_checkout_session_id == session_id)
        .with_for_update(of=Reservation)
    )


async def checkout_completed(db: AsyncSession, session_id: str, payment_intent_id: str) -> None:
    """Webhook: the investor finished Checkout. Activate a still-pending hold; void a late payment.
    Raises PaymentError when Stripe cannot be asked, so the webhook fails and Stripe retries it."""
    reservation = await _by_session_for_update(db, session_id)
    if reservation is None or reservation.stripe_payment_intent_id is not None:
        await db.rollback()  # Unknown session, or this payment was already handled.
        return
    now = await _now(db)
    if reservation.status == ReservationStatus.pending and reservation.expires_at <= now:
        # Lazy expiry has not run yet, but the hold has lapsed.
        await _end(db, reservation, ReservationStatus.abandoned, DealStatus.available, reservation.expires_at)
        reservation = await _by_session_for_update(db, session_id)
        assert reservation is not None

    if reservation.status == ReservationStatus.pending:
        intent_status = await payments.payment_intent_status(payment_intent_id)
        if intent_status != "requires_capture":
            logger.warning(
                "Checkout %s completed with payment intent in %s; leaving it pending", session_id, intent_status
            )
            await db.rollback()
            return
        reservation.status = ReservationStatus.active
        reservation.deposit_status = DepositStatus.held
        reservation.stripe_payment_intent_id = payment_intent_id
        reservation.expires_at = reservation_expires_at(now)
        await db.commit()
        return

    # Paid after the hold ended: never activate, give the money back.
    reservation.stripe_payment_intent_id = payment_intent_id
    try:
        await payments.void(payment_intent_id)
        reservation.deposit_status = DepositStatus.released
    except PaymentError as err:
        logger.warning("Could not void late deposit for reservation %s: %s", reservation.id, err)
        reservation.deposit_status = DepositStatus.held  # The release sweep retries it.
    await db.commit()


async def checkout_expired(db: AsyncSession, session_id: str) -> None:
    """Webhook: the Checkout Session closed unpaid."""
    reservation = await _by_session_for_update(db, session_id)
    if reservation is None or reservation.status != ReservationStatus.pending:
        await db.rollback()
        return
    await _end(db, reservation, ReservationStatus.abandoned, DealStatus.available)
