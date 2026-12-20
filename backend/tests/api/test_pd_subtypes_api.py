"""Feature 14: PD subtypes through the deal, agent, criteria and requirements APIs."""
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Deal, Role
from tests.factories import attribute, make_deal, make_user

PD = "permitted-development"
KEY = "test-agent-key"


def new_deal(**overrides: object) -> dict:
    body = {
        "title": "PD block",
        "price_pence": 100_000_00,
        "yield_pct": "6.00",
        "property_type_tags": [PD],
        "pd_subtype": "office-blocks",
        "outcode": "M1",
    }
    body.update(overrides)
    return body


@pytest.fixture
async def world(db: AsyncSession, login):
    operator = await make_user(db, Role.operator)
    partner = await make_user(db, Role.partner)
    investor = await make_user(db, Role.investor)
    await attribute(db, investor, partner)
    return {
        "db": db,
        "operator": operator,
        "partner": partner,
        "investor": investor,
        "as_operator": await login(operator),
        "as_partner": await login(partner),
        "as_investor": await login(investor),
    }


def field_error(response, field: str) -> bool:
    return response.status_code == 422 and any(e["loc"][-1] == field for e in response.json()["detail"])


async def test_create_pd_deal_requires_subtype(world) -> None:
    ok = await world["as_operator"].post("/deals", json=new_deal())
    assert ok.status_code == 201
    assert ok.json()["pd_subtype"] == "office-blocks"
    missing = await world["as_operator"].post("/deals", json=new_deal(pd_subtype=None))
    assert field_error(missing, "pd_subtype")
    omitted = new_deal()
    del omitted["pd_subtype"]
    assert field_error(await world["as_operator"].post("/deals", json=omitted), "pd_subtype")
    without_pd = await world["as_operator"].post("/deals", json=new_deal(property_type_tags=["short-leases"]))
    assert field_error(without_pd, "pd_subtype")


async def test_existing_pd_deal_without_subtype_must_choose_on_save(world, db: AsyncSession) -> None:
    deal = await make_deal(db, world["operator"], tags=[PD])  # As migrated: no subtype.
    title_only = await world["as_operator"].patch(f"/deals/{deal.id}", json={"title": "Renamed"})
    assert field_error(title_only, "pd_subtype")
    await db.refresh(deal)
    assert deal.title == "Test deal"
    chosen = await world["as_operator"].patch(
        f"/deals/{deal.id}", json={"title": "Renamed", "pd_subtype": "shops-with-uppers"}
    )
    assert chosen.status_code == 200
    assert chosen.json()["pd_subtype"] == "shops-with-uppers"


async def test_removing_pd_clears_the_subtype(world) -> None:
    created = (await world["as_operator"].post("/deals", json=new_deal())).json()
    response = await world["as_operator"].patch(
        f"/deals/{created['id']}", json={"property_type_tags": ["short-leases"]}
    )
    assert response.status_code == 200
    assert response.json()["pd_subtype"] is None
    bad = await world["as_operator"].patch(
        f"/deals/{created['id']}", json={"pd_subtype": "office-blocks"}
    )
    assert field_error(bad, "pd_subtype")


async def test_filter_by_subtype(world) -> None:
    for subtype in ("office-blocks", "shops-with-uppers"):
        await world["as_operator"].post("/deals", json=new_deal(title=subtype, pd_subtype=subtype))
    await world["as_operator"].post("/deals", json=new_deal(title="lease", property_type_tags=["short-leases"], pd_subtype=None))
    listed = await world["as_operator"].get("/deals", params={"pd_subtype": "office-blocks"})
    assert [d["title"] for d in listed.json()] == ["office-blocks"]
    bad = await world["as_operator"].get("/deals", params={"pd_subtype": "castles"})
    assert bad.status_code == 422


@pytest.fixture
def agent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, str]:
    monkeypatch.setattr(settings, "agent_api_key", KEY)
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    return {"X-API-Key": KEY}


def agent_body(**overrides: object) -> dict:
    body = {"title": "Pushed", "price_pence": 100_000_00, "property_types": ["Permitted Development"],
            "outcode": "M1", "source_reference": "PD-1"}
    body.update(overrides)
    return body


async def test_agent_push_with_and_without_subtype(client, db: AsyncSession, agent) -> None:
    without = await client.post("/agent/deals", headers=agent, json=agent_body())
    assert without.status_code == 201
    named = await client.post(
        "/agent/deals", headers=agent, json=agent_body(source_reference="PD-2", pd_subtype="Other Class E")
    )
    assert named.status_code == 201
    stored = {
        d.source_reference: d.pd_subtype for d in (await db.scalars(select(Deal))).all()
    }
    assert stored == {"PD-1": None, "PD-2": "other-class-e"}
    bad = await client.post(
        "/agent/deals",
        headers=agent,
        json=agent_body(source_reference="PD-3", property_types=["Short Leases"], pd_subtype="office-blocks"),
    )
    assert field_error(bad, "pd_subtype")


async def test_partner_and_investor_narrowing(world, db: AsyncSession) -> None:
    op = world["as_operator"]
    ids = {}
    for subtype in ("office-blocks", "shops-with-uppers"):
        ids[subtype] = (await op.post("/deals", json=new_deal(title=subtype, pd_subtype=subtype))).json()["id"]
    untyped = await make_deal(db, world["operator"], title="untyped", tags=[PD])

    criteria = await op.patch(
        f"/partners/{world['partner'].id}/criteria",
        json={"property_type_tags": [PD], "pd_subtypes": ["office-blocks", "shops-with-uppers"]},
    )
    assert criteria.status_code == 200
    assert criteria.json()["criteria"]["pd_subtypes"] == ["shops-with-uppers", "office-blocks"]

    seen = {d["title"] for d in (await world["as_partner"].get("/deals")).json()}
    assert seen == {"office-blocks", "shops-with-uppers", "untyped"}

    requirements = await world["as_partner"].patch(
        f"/me/investors/{world['investor'].id}/requirements",
        json={"property_type_tags": [PD], "pd_subtypes": ["office-blocks"]},
    )
    assert requirements.status_code == 200
    assert requirements.json()["requirements"]["pd_subtypes"] == ["office-blocks"]
    seen = {d["title"] for d in (await world["as_investor"].get("/deals")).json()}
    assert seen == {"office-blocks", "untyped"}
    hidden = await world["as_investor"].get(f"/deals/{ids['shops-with-uppers']}")
    assert hidden.status_code == 404
    mine = await world["as_investor"].get("/me/requirements")
    assert mine.json()["requirements"]["pd_subtypes"] == ["office-blocks"]
    assert untyped.id


async def test_subtypes_need_pd_and_dropping_pd_clears_them(world) -> None:
    op = world["as_operator"]
    url = f"/partners/{world['partner'].id}/criteria"
    bad = await op.patch(url, json={"property_type_tags": ["short-leases"], "pd_subtypes": ["office-blocks"]})
    assert field_error(bad, "pd_subtypes")
    await op.patch(url, json={"property_type_tags": [PD], "pd_subtypes": ["office-blocks"]})
    cleared = await op.patch(url, json={"property_type_tags": ["short-leases"]})
    assert cleared.json()["criteria"]["pd_subtypes"] == []

    req_url = f"/me/investors/{world['investor'].id}/requirements"
    bad = await world["as_partner"].patch(req_url, json={"pd_subtypes": ["office-blocks"]})
    assert field_error(bad, "pd_subtypes")
    await world["as_partner"].patch(req_url, json={"property_type_tags": [PD], "pd_subtypes": ["office-blocks"]})
    cleared = await world["as_partner"].patch(req_url, json={"property_type_tags": []})
    assert cleared.json()["requirements"]["pd_subtypes"] == []
