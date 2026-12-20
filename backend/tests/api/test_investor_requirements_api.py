import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Role
from tests.factories import attribute, make_user, uuid_str

EMPTY = {"property_type_tags": [], "pd_subtypes": [], "locations": []}


@pytest.fixture
async def world(db: AsyncSession, login):
    operator = await make_user(db, Role.operator)
    partner = await make_user(db, Role.partner, name="Pat Partner")
    other_partner = await make_user(db, Role.partner)
    zed = await make_user(db, Role.investor, name="zed Investor")
    amy = await make_user(db, Role.investor, name="Amy Investor")
    others = await make_user(db, Role.investor, name="Other's Investor")
    direct = await make_user(db, Role.investor)
    await attribute(db, zed, partner)
    await attribute(db, amy, partner)
    await attribute(db, others, other_partner)
    return {
        "ids": {"zed": str(zed.id), "amy": str(amy.id), "others": str(others.id), "direct": str(direct.id)},
        "op": await login(operator),
        "partner": await login(partner),
        "other_partner": await login(other_partner),
        "amy": await login(amy),
        "direct": await login(direct),
    }


async def test_partner_lists_only_own_investors_sorted(world) -> None:
    response = await world["partner"].get("/me/investors")
    assert response.status_code == 200
    body = response.json()
    assert [row["name"] for row in body] == ["Amy Investor", "zed Investor"]
    assert body[0]["user_id"] == world["ids"]["amy"]
    assert body[0]["email"].endswith("@test.example")
    assert body[0]["linked_at"]
    assert all(row["requirements"] == EMPTY for row in body)


async def test_patch_creates_then_updates_only_sent_fields(world) -> None:
    url = f"/me/investors/{world['ids']['amy']}/requirements"
    first = await world["partner"].patch(url, json={"property_type_tags": ["short-leases"]})
    assert first.status_code == 200
    assert first.json()["name"] == "Amy Investor"
    assert first.json()["requirements"] == {**EMPTY, "property_type_tags": ["short-leases"]}

    second = await world["partner"].patch(url, json={"locations": [{"code": "m1", "radius_km": 10}, {"code": "sk1"}]})
    assert second.json()["requirements"] == {
        "property_type_tags": ["short-leases"],
        "pd_subtypes": [],
        "locations": [{"code": "M1", "radius_km": 10.0}, {"code": "SK1", "radius_km": None}],
    }
    listed = {row["user_id"]: row for row in (await world["partner"].get("/me/investors")).json()}
    assert listed[world["ids"]["amy"]]["requirements"] == second.json()["requirements"]

    cleared = await world["partner"].patch(url, json=EMPTY)
    assert cleared.json()["requirements"] == EMPTY


async def test_patch_validation_error(world) -> None:
    url = f"/me/investors/{world['ids']['amy']}/requirements"
    for body in ({"uk_wide": True}, {"locations": [{"code": "!!"}]}, {"radius_km": 5}, {"outcodes": ["M1"]}, {"locations": [{"code": "M", "radius_km": 3}]}):
        assert (await world["partner"].patch(url, json=body)).status_code == 422


@pytest.mark.parametrize("target", ["others", "direct", "unknown"])
async def test_patch_other_or_unknown_investor_is_not_found(world, target: str) -> None:
    investor_id = world["ids"].get(target, uuid_str())
    response = await world["partner"].patch(
        f"/me/investors/{investor_id}/requirements", json={"locations": [{"code": "M"}]}
    )
    assert (response.status_code, response.json()["detail"]) == (404, "investor_not_found")
    # The owning partner still sees nothing changed.
    if target == "others":
        rows = (await world["other_partner"].get("/me/investors")).json()
        assert rows[0]["requirements"] == EMPTY


async def test_role_checks(world, client) -> None:
    patch_url = f"/me/investors/{world['ids']['amy']}/requirements"
    for viewer in ("op", "amy", "direct"):
        assert (await world[viewer].get("/me/investors")).status_code == 403
        assert (await world[viewer].patch(patch_url, json={})).status_code == 403
    for viewer in ("op", "partner"):
        assert (await world[viewer].get("/me/requirements")).status_code == 403
    assert (await client.get("/me/investors")).status_code == 401
    assert (await client.patch(patch_url, json={})).status_code == 401
    assert (await client.get("/me/requirements")).status_code == 401


async def test_investor_reads_own_requirements(world, db: AsyncSession) -> None:
    empty = await world["amy"].get("/me/requirements")
    assert empty.status_code == 200
    assert empty.json() == {"partner_display_name": "Pat Partner", "requirements": EMPTY}

    await world["partner"].patch(
        f"/me/investors/{world['ids']['amy']}/requirements", json={"property_type_tags": ["consented-sites"]}
    )
    saved = await world["amy"].get("/me/requirements")
    assert saved.json()["requirements"]["property_type_tags"] == ["consented-sites"]


async def test_operator_invited_investor_has_no_partner(world) -> None:
    response = await world["direct"].get("/me/requirements")
    assert (response.status_code, response.json()["detail"]) == (404, "no_partner")
