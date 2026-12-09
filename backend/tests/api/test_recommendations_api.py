"""Feature 10: partner recommend / send deal."""
import asyncio
import re

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import (
    AttributionSource,
    DealRecommendation,
    DealStatus,
    Invite,
    InvestorAttribution,
    RecommendationKind,
    Role,
    User,
)
from tests.factories import attribute, make_deal, make_user, set_criteria, set_requirements


class Mail:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.fail = False

    async def send(self, to: str, subject: str, body: str) -> None:
        if self.fail:
            raise OSError("smtp down")
        self.sent.append((to, subject, body))


@pytest.fixture(autouse=True)
def mail(monkeypatch: pytest.MonkeyPatch) -> Mail:
    # Every test fakes email: send goes through invites, recommend through partners.
    fake = Mail()
    monkeypatch.setattr("app.routers.invites.send_email", fake.send)
    monkeypatch.setattr("app.routers.partners.send_email", fake.send)
    return fake


@pytest.fixture
async def world(db: AsyncSession, login):
    operator = await make_user(db, Role.operator)
    partner = await make_user(db, Role.partner, name="Pat Partner")
    rival = await make_user(db, Role.partner)
    amy = await make_user(db, Role.investor, name="Amy Investor")
    zed = await make_user(db, Role.investor, name="zed Investor")
    picky = await make_user(db, Role.investor, name="Picky Investor")
    others = await make_user(db, Role.investor, name="Other's Investor")
    for investor in (amy, zed, picky):
        await attribute(db, investor, partner)
    await attribute(db, others, rival)
    # Picky only wants short leases, so the consented-sites deal is hidden from them.
    await set_requirements(db, picky, property_type_tags=["short-leases"], locations=[])
    deal = await make_deal(db, operator, title="Mill Lane plots", tags=["consented-sites"], outcode="M1")
    hidden = await make_deal(db, operator, title="Leeds block", tags=["residential-blocks"], outcode="LS1")
    await set_criteria(db, partner, property_type_tags=["consented-sites"])
    return {
        "deal": str(deal.id),
        "hidden": str(hidden.id),
        "ids": {"amy": str(amy.id), "zed": str(zed.id), "picky": str(picky.id), "others": str(others.id)},
        "users": {"amy": amy, "partner": partner},
        "op": await login(operator),
        "partner": await login(partner),
        "rival": await login(rival),
        "amy": await login(amy),
        "zed": await login(zed),
    }


def _url(deal: str, kind: str = "recommendations") -> str:
    return f"/me/deals/{deal}/{kind}"


async def _recommend(world, investor: str, note: str = "", deal: str | None = None) -> httpx.Response:
    return await world["partner"].post(
        _url(deal or world["deal"]), json={"investor_id": world["ids"][investor], "note": note}
    )


# Recommend


async def test_targets_list_linked_investors_with_eligibility(world) -> None:
    response = await world["partner"].get(_url(world["deal"]))
    assert response.status_code == 200
    rows = response.json()["investors"]
    assert [row["name"] for row in rows] == ["Amy Investor", "Picky Investor", "zed Investor"]
    assert {row["name"]: row["eligible"] for row in rows} == {
        "Amy Investor": True,
        "Picky Investor": False,
        "zed Investor": True,
    }
    assert all(row["recommended_at"] is None for row in rows)


async def test_recommend_stores_row_and_marks_target(world, db: AsyncSession) -> None:
    response = await _recommend(world, "amy", "  Worth a look.\nCall me.  ")
    assert response.status_code == 201
    body = response.json()
    assert body["investor_id"] == world["ids"]["amy"]
    assert body["note"] == "Worth a look.\nCall me."
    assert body["created_at"]

    row = await db.scalar(select(DealRecommendation))
    assert row.kind == RecommendationKind.recommend
    assert str(row.investor_id) == world["ids"]["amy"]
    assert row.recipient_email is None and row.invite_id is None

    rows = {r["name"]: r for r in (await world["partner"].get(_url(world["deal"]))).json()["investors"]}
    assert rows["Amy Investor"]["recommended_at"]
    assert rows["zed Investor"]["recommended_at"] is None


async def test_recommend_emails_the_investor(world, mail: Mail) -> None:
    assert (await _recommend(world, "amy", "Worth a look.\nCall me.")).status_code == 201
    assert len(mail.sent) == 1
    to, subject, body = mail.sent[0]
    assert to == world["users"]["amy"].email
    assert subject == "Pat Partner has recommended a deal for you on Deal Marketplace"
    assert body.startswith('Pat Partner thinks you\'ll be interested in "Mill Lane plots" on Deal Marketplace.\n\n')
    assert "> Worth a look.\n> Call me.\n" in body
    assert body.endswith(f"View the deal here:\n\n{settings.frontend_base_url}/deals/{world['deal']}\n")


async def test_recommend_email_without_note_has_no_quote(world, mail: Mail) -> None:
    assert (await _recommend(world, "amy")).status_code == 201
    assert ">" not in mail.sent[0][2]


async def test_duplicate_recommend_sends_no_second_email(world, mail: Mail) -> None:
    assert (await _recommend(world, "amy")).status_code == 201
    duplicate = await _recommend(world, "amy")
    assert duplicate.status_code == 409 and duplicate.json() == {"detail": "already_recommended"}
    assert len(mail.sent) == 1


async def test_recommend_email_failure_saves_nothing_and_can_retry(world, db: AsyncSession, mail: Mail) -> None:
    mail.fail = True
    failed = await _recommend(world, "amy", "Hi")
    assert failed.status_code == 502 and failed.json() == {"detail": "email_failed"}
    assert await db.scalar(select(func.count()).select_from(DealRecommendation)) == 0

    mail.fail = False
    assert (await _recommend(world, "amy", "Hi")).status_code == 201
    assert len(mail.sent) == 1
    assert await db.scalar(select(func.count()).select_from(DealRecommendation)) == 1


async def test_empty_note_is_stored_blank(world, db: AsyncSession) -> None:
    response = await world["partner"].post(_url(world["deal"]), json={"investor_id": world["ids"]["amy"]})
    assert response.status_code == 201
    assert (await db.scalar(select(DealRecommendation.note))) == ""


async def test_note_limit(world) -> None:
    assert (await _recommend(world, "amy", "x" * 500)).status_code == 201
    assert (await _recommend(world, "zed", "x" * 501)).status_code == 422
    # Trimmed before the limit applies.
    assert (await world["partner"].post(
        _url(world["deal"]), json={"investor_id": world["ids"]["zed"], "note": " " + "y" * 500 + " "}
    )).status_code == 201


async def test_recommend_errors(world, db: AsyncSession) -> None:
    assert (await _recommend(world, "amy", deal=world["hidden"])).json() == {"detail": "deal_not_found"}
    missing = await world["partner"].post(
        _url("00000000-0000-0000-0000-000000000000"), json={"investor_id": world["ids"]["amy"]}
    )
    assert missing.status_code == 404 and missing.json() == {"detail": "deal_not_found"}

    rival_investor = await _recommend(world, "others")
    assert rival_investor.status_code == 404
    assert rival_investor.json() == {"detail": "investor_not_found"}

    picky = await _recommend(world, "picky")
    assert picky.status_code == 409 and picky.json() == {"detail": "not_eligible"}

    assert (await _recommend(world, "amy")).status_code == 201
    again = await _recommend(world, "amy", "second")
    assert again.status_code == 409 and again.json() == {"detail": "already_recommended"}

    await db.execute(text("UPDATE deals SET status = 'sold' WHERE id = :id"), {"id": world["deal"]})
    await db.commit()
    sold = await _recommend(world, "zed")
    assert sold.status_code == 409 and sold.json() == {"detail": "deal_sold"}
    assert (await world["partner"].get(_url(world["deal"]))).json() == {"detail": "deal_sold"}


async def test_concurrent_duplicates_give_one_row(world, db: AsyncSession) -> None:
    results = await asyncio.gather(*(_recommend(world, "zed") for _ in range(3)))
    assert sorted(r.status_code for r in results) == [201, 409, 409]
    assert (await db.execute(text("SELECT count(*) FROM deal_recommendations"))).scalar() == 1


async def test_rival_partner_cannot_target_another_partners_investor(world) -> None:
    response = await world["rival"].post(_url(world["deal"]), json={"investor_id": world["ids"]["amy"]})
    # The rival has no criteria set, so the deal is visible to them; the investor is not theirs.
    assert response.status_code == 404
    assert response.json() == {"detail": "investor_not_found"}


async def test_partner_only(world, client: httpx.AsyncClient) -> None:
    body = {"investor_id": world["ids"]["amy"]}
    assert (await client.get(_url(world["deal"]))).status_code == 401
    assert (await client.post(_url(world["deal"]), json=body)).status_code == 401
    assert (await client.post(_url(world["deal"], "sends"), json={"email": "a@b.example"})).status_code == 401
    for role in ("op", "amy"):
        assert (await world[role].get(_url(world["deal"]))).status_code == 403
        assert (await world[role].post(_url(world["deal"]), json=body)).status_code == 403
        assert (await world[role].post(_url(world["deal"], "sends"), json={"email": "a@b.example"})).status_code == 403


async def test_partner_without_profile_gets_no_profile(world, db: AsyncSession) -> None:
    await db.execute(
        text("DELETE FROM partner_profiles WHERE user_id = :id"), {"id": str(world["users"]["partner"].id)}
    )
    await db.commit()
    response = await world["partner"].get(_url(world["deal"]))
    assert response.status_code == 404 and response.json() == {"detail": "no_profile"}


async def test_recommendation_shows_only_to_its_investor(world) -> None:
    await _recommend(world, "amy", "Good yield")
    detail = (await world["amy"].get(f"/deals/{world['deal']}")).json()
    assert detail["recommendation"]["partner_name"] == "Pat Partner"
    assert detail["recommendation"]["note"] == "Good yield"
    assert detail["recommendation"]["created_at"]
    listed = {d["id"]: d for d in (await world["amy"].get("/deals")).json()}
    assert listed[world["deal"]]["recommendation"]["note"] == "Good yield"

    for viewer in ("zed", "partner", "op"):
        assert (await world[viewer].get(f"/deals/{world['deal']}")).json()["recommendation"] is None
        assert all(d["recommendation"] is None for d in (await world[viewer].get("/deals")).json())


# Send


async def test_send_creates_deal_invite_and_row(world, db: AsyncSession, mail: Mail) -> None:
    response = await world["partner"].post(
        _url(world["deal"], "sends"), json={"email": " New@Person.Example ", "note": "Line one\nLine two"}
    )
    assert response.status_code == 201
    assert response.json()["email"] == "new@person.example"
    assert response.json()["expires_at"]

    [(to, subject, body)] = mail.sent
    assert to == "new@person.example"
    assert subject == "Pat Partner has shared a deal with you on Deal Marketplace"
    assert 'Pat Partner thinks you\'ll be interested in "Mill Lane plots" on Deal Marketplace.' in body
    assert "> Line one\n> Line two\n" in body
    assert "/invite/" in body and "valid for 7 days" in body

    invite = await db.scalar(select(Invite).where(Invite.email == "new@person.example"))
    assert str(invite.deal_id) == world["deal"] and invite.role == Role.investor
    row = await db.scalar(select(DealRecommendation))
    assert row.kind == RecommendationKind.send
    assert row.invite_id == invite.id and row.recipient_email == "new@person.example"
    assert row.investor_id is None and row.note == "Line one\nLine two"


async def test_send_without_note_has_no_quote(world, mail: Mail) -> None:
    assert (await world["partner"].post(_url(world["deal"], "sends"), json={"email": "x@y.example"})).status_code == 201
    assert ">" not in mail.sent[0][2]


async def test_send_errors(world, db: AsyncSession, mail: Mail) -> None:
    existing = await world["partner"].post(
        _url(world["deal"], "sends"), json={"email": world["users"]["amy"].email}
    )
    assert existing.status_code == 409 and existing.json() == {"detail": "user_exists"}

    assert (await world["partner"].post(_url(world["deal"], "sends"), json={"email": "p@q.example"})).status_code == 201
    pending = await world["partner"].post(_url(world["deal"], "sends"), json={"email": "p@q.example"})
    assert pending.status_code == 409 and pending.json() == {"detail": "invite_pending"}

    hidden = await world["partner"].post(_url(world["hidden"], "sends"), json={"email": "h@q.example"})
    assert hidden.status_code == 404 and hidden.json() == {"detail": "deal_not_found"}

    bad = await world["partner"].post(_url(world["deal"], "sends"), json={"email": "not-an-email"})
    assert bad.status_code == 422
    long_note = await world["partner"].post(
        _url(world["deal"], "sends"), json={"email": "n@q.example", "note": "x" * 501}
    )
    assert long_note.status_code == 422

    await db.execute(text("UPDATE deals SET status = 'sold' WHERE id = :id"), {"id": world["deal"]})
    await db.commit()
    sold = await world["partner"].post(_url(world["deal"], "sends"), json={"email": "s@q.example"})
    assert sold.status_code == 409 and sold.json() == {"detail": "deal_sold"}
    assert len(mail.sent) == 1


async def test_send_email_failure_leaves_nothing(world, db: AsyncSession, mail: Mail) -> None:
    mail.fail = True
    response = await world["partner"].post(_url(world["deal"], "sends"), json={"email": "f@q.example"})
    assert response.status_code == 502 and response.json() == {"detail": "email_failed"}
    assert (await db.execute(text("SELECT count(*) FROM invites"))).scalar() == 0
    assert (await db.execute(text("SELECT count(*) FROM deal_recommendations"))).scalar() == 0


async def _token(mail: Mail) -> str:
    match = re.search(r"/invite/([A-Za-z0-9_-]+)", mail.sent[-1][2])
    assert match
    return match.group(1)


async def test_accepting_sent_invite_attributes_and_recommends(
    world, db: AsyncSession, mail: Mail, client: httpx.AsyncClient
) -> None:
    await world["partner"].post(_url(world["deal"], "sends"), json={"email": "join@q.example", "note": "Call me"})
    token = await _token(mail)

    preview = await client.get(f"/invites/{token}")
    assert preview.status_code == 200
    assert preview.json()["deal"] == {"id": world["deal"], "title": "Mill Lane plots"}

    accepted = await client.post(f"/invites/{token}/accept", json={"name": "Jo Joiner"})
    assert accepted.status_code == 201
    user = await db.scalar(select(User).where(User.email == "join@q.example"))
    attribution = await db.get(InvestorAttribution, user.id)
    assert attribution.partner_id == world["users"]["partner"].id
    assert attribution.source == AttributionSource.recommend_send
    row = await db.scalar(select(DealRecommendation))
    assert row.investor_id == user.id

    detail = await client.get(f"/deals/{world['deal']}")
    assert detail.status_code == 200
    assert detail.json()["recommendation"]["partner_name"] == "Pat Partner"
    assert detail.json()["recommendation"]["note"] == "Call me"


async def test_plain_invite_preview_has_no_deal(world, mail: Mail, client: httpx.AsyncClient) -> None:
    assert (await world["partner"].post("/invites", json={"email": "plain@q.example", "role": "investor"})).status_code == 201
    preview = await client.get(f"/invites/{await _token(mail)}")
    assert preview.json()["deal"] is None


async def test_deleting_deal_keeps_invite_usable(world, db: AsyncSession, mail: Mail, client: httpx.AsyncClient) -> None:
    await world["partner"].post(_url(world["deal"], "sends"), json={"email": "gone@q.example"})
    token = await _token(mail)
    await db.execute(text("DELETE FROM deals WHERE id = :id"), {"id": world["deal"]})
    await db.commit()
    assert (await client.get(f"/invites/{token}")).json()["deal"] is None
    accepted = await client.post(f"/invites/{token}/accept", json={"name": "Gone"})
    assert accepted.status_code == 201
    user = await db.scalar(select(User).where(User.email == "gone@q.example"))
    # The invite lost its deal, so it is a plain partner invite now.
    assert (await db.get(InvestorAttribution, user.id)).source == AttributionSource.invite
