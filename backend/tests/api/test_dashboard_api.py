"""Feature 12: sourcer dashboard."""
from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AttributionSource,
    DealRecommendation,
    InvestorAttribution,
    PartnerProfile,
    RecommendationKind,
    Reservation,
    ReservationStatus,
    Role,
)
from tests.factories import attribute, make_deal, make_user


async def _now(db: AsyncSession):
    return await db.scalar(select(func.now()))


async def _reservation(db, deal, investor, status: ReservationStatus, ended_ago: timedelta | None = None):
    now = await _now(db)
    ended = None if ended_ago is None else now - ended_ago
    db.add(
        Reservation(
            deal_id=deal.id,
            investor_id=investor.id,
            status=status,
            created_at=now - timedelta(days=5),
            expires_at=now + timedelta(days=1),
            ended_at=ended,
        )
    )
    await db.commit()


async def _recommend(db, partner, deal, *, investor=None, kind=RecommendationKind.recommend, email=None, ago=0):
    now = await _now(db)
    db.add(
        DealRecommendation(
            partner_id=partner.id,
            deal_id=deal.id,
            kind=kind,
            investor_id=investor.id if investor else None,
            recipient_email=email,
            created_at=now - timedelta(minutes=ago),
        )
    )
    await db.commit()


@pytest.fixture
async def world(db: AsyncSession, login):
    operator = await make_user(db, Role.operator)
    partner = await make_user(db, Role.partner, name="Pat Partner")
    rival = await make_user(db, Role.partner)
    return {
        "db": db,
        "operator": operator,
        "partner": partner,
        "rival": rival,
        "as_partner": await login(partner),
        "login": login,
    }


async def _get(world):
    response = await world["as_partner"].get("/me/dashboard")
    assert response.status_code == 200
    return response.json()


async def test_new_partner_has_empty_sections(world) -> None:
    body = await _get(world)
    assert body == {
        "recommendations": {"recommended": 0, "sent": 0, "joined": 0, "recent": []},
        "referred_buyers": {"total": 0, "last_30_days": 0, "recent": []},
        "attributed_deals": {"total": 0, "deals": []},
    }


async def test_recommendations_newest_first_limited_with_totals(world, db: AsyncSession) -> None:
    deal = await make_deal(db, world["operator"], title="Mill Lane")
    for i in range(12):
        investor = await make_user(db, Role.investor, name=f"Inv {i:02d}")
        await attribute(db, investor, world["partner"])
        await _recommend(db, world["partner"], deal, investor=investor, ago=100 - i)
    body = (await _get(world))["recommendations"]
    assert (body["recommended"], body["sent"], body["joined"]) == (12, 0, 0)
    assert len(body["recent"]) == 10
    assert [r["recipient"] for r in body["recent"][:2]] == ["Inv 11", "Inv 10"]
    first = body["recent"][0]
    assert first["deal_title"] == "Mill Lane" and first["kind"] == "recommend" and first["joined"] is False


async def test_send_shows_email_then_name_when_joined(world, db: AsyncSession) -> None:
    deal = await make_deal(db, world["operator"])
    await _recommend(db, world["partner"], deal, kind=RecommendationKind.send, email="new@example.com", ago=5)
    body = (await _get(world))["recommendations"]
    assert (body["sent"], body["joined"]) == (1, 0)
    assert body["recent"][0]["recipient"] == "new@example.com" and body["recent"][0]["joined"] is False

    joined = await make_user(db, Role.investor, name="Newly Joined")
    row = await db.scalar(select(DealRecommendation))
    row.investor_id = joined.id
    await db.commit()
    body = (await _get(world))["recommendations"]
    assert (body["sent"], body["joined"]) == (1, 1)
    assert body["recent"][0]["recipient"] == "Newly Joined" and body["recent"][0]["joined"] is True


async def test_referred_buyers_counts_window_and_limit(world, db: AsyncSession) -> None:
    now = await _now(db)
    sources = [AttributionSource.landing_page, AttributionSource.invite, AttributionSource.recommend_send]
    for i in range(7):
        investor = await make_user(db, Role.investor, name=f"Buyer {i}")
        db.add(
            InvestorAttribution(
                investor_id=investor.id,
                partner_id=world["partner"].id,
                source=sources[i % 3],
                # Buyers 0 and 1 linked more than 30 days ago; the rest inside the window, newest last.
                created_at=now - (timedelta(days=40 + i) if i < 2 else timedelta(days=10 - i)),
            )
        )
    await db.commit()
    body = (await _get(world))["referred_buyers"]
    assert (body["total"], body["last_30_days"]) == (7, 5)
    assert [b["name"] for b in body["recent"]] == ["Buyer 6", "Buyer 5", "Buyer 4", "Buyer 3", "Buyer 2"]
    assert body["recent"][0]["source"] == "landing_page"
    assert body["recent"][0]["email"].endswith("@test.example")


async def test_only_completed_sales_are_attributed(world, db: AsyncSession) -> None:
    buyer = await make_user(db, Role.investor, name="Bea Buyer")
    await attribute(db, buyer, world["partner"])
    sold_old = await make_deal(db, world["operator"], title="Old sale")
    sold_new = await make_deal(db, world["operator"], title="New sale")
    await _reservation(db, sold_old, buyer, ReservationStatus.completed, timedelta(days=3))
    await _reservation(db, sold_new, buyer, ReservationStatus.completed, timedelta(days=1))
    for status in (
        ReservationStatus.released,
        ReservationStatus.cancelled,
        ReservationStatus.expired,
        ReservationStatus.abandoned,
    ):
        await _reservation(db, await make_deal(db, world["operator"], title=status.value), buyer, status, timedelta(days=2))
    # Only one pending-or-active reservation per investor, so the live one uses another linked investor.
    other = await make_user(db, Role.investor)
    await attribute(db, other, world["partner"])
    await _reservation(db, await make_deal(db, world["operator"], title="active"), other, ReservationStatus.active)

    body = (await _get(world))["attributed_deals"]
    assert body["total"] == 2
    assert [d["title"] for d in body["deals"]] == ["New sale", "Old sale"]
    assert body["deals"][0]["buyer_name"] == "Bea Buyer"
    assert body["deals"][0]["price_pence"] == 100_000_00
    assert body["deals"][0]["deal_id"] == str(sold_new.id)


async def test_rival_data_never_appears(world, db: AsyncSession) -> None:
    rival = world["rival"]
    deal = await make_deal(db, world["operator"])
    theirs = await make_user(db, Role.investor)
    await attribute(db, theirs, rival)
    await _recommend(db, rival, deal, investor=theirs)
    await _recommend(db, rival, deal, kind=RecommendationKind.send, email="x@example.com")
    await _reservation(db, deal, theirs, ReservationStatus.completed, timedelta(days=1))
    direct = await make_user(db, Role.investor)  # operator-invited, no partner
    await _reservation(db, await make_deal(db, world["operator"]), direct, ReservationStatus.completed, timedelta(days=1))

    body = await _get(world)
    assert body["recommendations"]["recent"] == [] and body["recommendations"]["sent"] == 0
    assert body["referred_buyers"]["total"] == 0
    assert body["attributed_deals"]["total"] == 0

    rival_view = (await (await world["login"](rival)).get("/me/dashboard")).json()
    assert rival_view["recommendations"]["recommended"] == 1
    assert rival_view["attributed_deals"]["total"] == 1


async def test_access(world, db: AsyncSession, client) -> None:
    assert (await client.get("/me/dashboard")).status_code == 401
    for role in (Role.operator, Role.investor):
        user = await make_user(db, role)
        assert (await (await world["login"](user)).get("/me/dashboard")).status_code == 403
    await db.delete(await db.get(PartnerProfile, world["partner"].id))
    await db.commit()
    response = await world["as_partner"].get("/me/dashboard")
    assert (response.status_code, response.json()) == (404, {"detail": "no_profile"})
