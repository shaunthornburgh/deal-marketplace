"""Small builders for database-backed API tests."""

import itertools
import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AttributionSource,
    Deal,
    InvestorAttribution,
    InvestorRequirements,
    PartnerProfile,
    Role,
    Session,
    User,
)
from app.security import SESSION_TTL, hash_token, new_token, now

_counter = itertools.count(1)


async def make_user(db: AsyncSession, role: Role, name: str | None = None) -> User:
    n = next(_counter)
    user = User(email=f"{role.value}{n}@test.example", name=name or f"{role.value.title()} {n}", role=role)
    db.add(user)
    await db.flush()
    if role == Role.partner:
        db.add(PartnerProfile(user_id=user.id, slug=f"partner-{n}", display_name=user.name))
    await db.commit()
    return user


async def make_deal(
    db: AsyncSession,
    operator: User,
    *,
    title: str = "Test deal",
    tags: list[str] | None = None,
    outcode: str = "M1",
    source_reference: str | None = "SRC-1",
) -> Deal:
    deal = Deal(
        title=title,
        price_pence=100_000_00,
        yield_pct=Decimal("6.50"),
        property_type_tags=tags or ["consented-sites"],
        outcode=outcode,
        source_reference=source_reference,
        created_by_id=operator.id,
    )
    db.add(deal)
    await db.commit()
    return deal


async def attribute(
    db: AsyncSession, investor: User, partner: User, source: AttributionSource = AttributionSource.invite
) -> None:
    db.add(InvestorAttribution(investor_id=investor.id, partner_id=partner.id, source=source))
    await db.commit()


async def set_criteria(db: AsyncSession, partner: User, **fields: object) -> None:
    profile = await db.get(PartnerProfile, partner.id)
    assert profile is not None
    for name, value in fields.items():
        setattr(profile, name, value)
    await db.commit()


async def set_requirements(db: AsyncSession, investor: User, **fields: object) -> None:
    db.add(InvestorRequirements(investor_id=investor.id, **fields))
    await db.commit()


async def new_session_token(db: AsyncSession, user: User) -> str:
    token = new_token()
    db.add(Session(user_id=user.id, token_hash=hash_token(token), expires_at=now() + SESSION_TTL))
    await db.commit()
    return token


def uuid_str() -> str:
    return str(uuid.uuid4())


async def activate(db: AsyncSession, deal_id: str | uuid.UUID, payment_intent_id: str | None = None) -> str:
    """Complete the pending reservation on a deal through the real webhook handler; return its intent id."""
    from sqlalchemy import select

    from app.models import Reservation, ReservationStatus
    from app.reservations import checkout_completed

    session_id = await db.scalar(
        select(Reservation.stripe_checkout_session_id).where(
            Reservation.deal_id == uuid.UUID(str(deal_id)), Reservation.status == ReservationStatus.pending
        )
    )
    assert session_id is not None, "no pending reservation to activate"
    intent = payment_intent_id or f"pi_{session_id}"
    await checkout_completed(db, session_id, intent)
    return intent
