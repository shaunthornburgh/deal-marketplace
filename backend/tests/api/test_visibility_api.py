import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Role
from tests.factories import attribute, make_deal, make_user, set_criteria, set_requirements


@pytest.fixture
async def world(db: AsyncSession, login):
    operator = await make_user(db, Role.operator)
    partner = await make_user(db, Role.partner)
    open_partner = await make_user(db, Role.partner)
    attributed = await make_user(db, Role.investor)
    narrowed = await make_user(db, Role.investor)
    direct = await make_user(db, Role.investor)
    await attribute(db, attributed, partner)
    await attribute(db, narrowed, partner)
    await set_criteria(db, partner, property_type_tags=["consented-sites"], locations=[{"code": "M", "radius_km": None}])
    manchester = await make_deal(db, operator, title="Manchester retail", tags=["consented-sites"], outcode="M1")
    london = await make_deal(db, operator, title="London office", tags=["permitted-development"], outcode="SW1A")
    m_office = await make_deal(db, operator, title="Manchester office", tags=["permitted-development"], outcode="M2")
    m_site = await make_deal(db, operator, title="Manchester site", tags=["consented-sites"], outcode="M20")
    # Narrowed to M1 within the partner's M area.
    await set_requirements(db, narrowed, locations=[{"code": "M1", "radius_km": None}])
    return {
        "ids": {"narrowed": str(narrowed.id)},
        "deals": {
            "manchester": str(manchester.id),
            "london": str(london.id),
            "m_office": str(m_office.id),
            "m_site": str(m_site.id),
        },
        "op": await login(operator),
        "partner": await login(partner),
        "open_partner": await login(open_partner),
        "attributed": await login(attributed),
        "narrowed": await login(narrowed),
        "direct": await login(direct),
    }


async def _titles(client) -> list[str]:
    response = await client.get("/deals")
    assert response.status_code == 200
    return sorted(d["title"] for d in response.json())


async def test_scoped_viewers_see_only_matching_deals(world) -> None:
    for viewer in ("partner", "attributed"):
        assert await _titles(world[viewer]) == ["Manchester retail", "Manchester site"]


async def test_unrestricted_viewers_see_everything(world) -> None:
    everything = ["London office", "Manchester office", "Manchester retail", "Manchester site"]
    for viewer in ("op", "direct", "open_partner"):
        assert await _titles(world[viewer]) == everything


@pytest.mark.parametrize("hidden", ["london", "m_office"])
async def test_out_of_scope_deal_looks_missing(world, hidden: str) -> None:
    deal = world["deals"][hidden]
    for viewer in ("partner", "attributed"):
        detail = await world[viewer].get(f"/deals/{deal}")
        assert (detail.status_code, detail.json()["detail"]) == (404, "deal_not_found")
    reserve = await world["attributed"].post(f"/deals/{deal}/reservation")
    assert (reserve.status_code, reserve.json()["detail"]) == (404, "deal_not_found")


async def test_source_reference_is_operator_only(world) -> None:
    deal = world["deals"]["manchester"]
    for viewer in ("partner", "attributed", "direct"):
        assert (await world[viewer].get(f"/deals/{deal}")).json()["source_reference"] is None
        assert all(d["source_reference"] is None for d in (await world[viewer].get("/deals")).json())
    assert (await world["op"].get(f"/deals/{deal}")).json()["source_reference"] == "SRC-1"


async def test_requirements_narrow_within_partner_criteria(world) -> None:
    assert await _titles(world["narrowed"]) == ["Manchester retail"]
    hidden = world["deals"]["m_site"]
    detail = await world["narrowed"].get(f"/deals/{hidden}")
    assert (detail.status_code, detail.json()["detail"]) == (404, "deal_not_found")
    reserve = await world["narrowed"].post(f"/deals/{hidden}/reservation")
    assert (reserve.status_code, reserve.json()["detail"]) == (404, "deal_not_found")
    # Partner and other viewers are unaffected by one investor's requirements.
    assert await _titles(world["partner"]) == ["Manchester retail", "Manchester site"]


async def test_requirements_cannot_widen(world) -> None:
    url = f"/me/investors/{world['ids']['narrowed']}/requirements"
    await world["partner"].patch(url, json={"locations": [{"code": "SW"}], "property_type_tags": ["permitted-development"]})
    assert await _titles(world["narrowed"]) == []


async def test_clearing_requirements_restores_partner_matches(world) -> None:
    url = f"/me/investors/{world['ids']['narrowed']}/requirements"
    response = await world["partner"].patch(url, json={"locations": []})
    assert response.status_code == 200
    assert await _titles(world["narrowed"]) == ["Manchester retail", "Manchester site"]


async def test_requirement_radius_narrows_by_distance(world) -> None:
    url = f"/me/investors/{world['ids']['narrowed']}/requirements"
    # M20 is about 6 km from M1: inside 10 km, outside 2 km.
    wide = await world["partner"].patch(url, json={"locations": [{"code": "M1", "radius_km": 10}]})
    assert wide.status_code == 200
    assert await _titles(world["narrowed"]) == ["Manchester retail", "Manchester site"]
    await world["partner"].patch(url, json={"locations": [{"code": "M1", "radius_km": 2}]})
    assert await _titles(world["narrowed"]) == ["Manchester retail"]
