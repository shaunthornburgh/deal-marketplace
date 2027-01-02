"""Feature 17: structured analysis through the agent push and the deal detail API."""
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Deal, Role
from tests.factories import attribute, make_deal, make_user

KEY = "test-agent-key"
ANALYSIS = {
    "scenarios": [
        {
            "name": "Refurb and sell",
            "summary": "Convert the uppers to flats.",
            "metrics": [{"label": "Total net cost", "value": "£2.77m"}],
            "inputs": [{"label": "Build cost", "value": "£170 / sq ft"}],
            "assumptions": ["Shops sell for £450k"],
            "risks": ["GIA not yet known"],
            "comps": {"columns": ["Address", "Price"], "rows": [["29 The Mint", "£247,500"]]},
        },
        {"name": "  Develop and keep  ", "metrics": [{"label": "Refinance value", "value": "£3.85m"}]},
    ]
}
STORED = {
    "scenarios": [
        ANALYSIS["scenarios"][0],
        {"name": "Develop and keep", "summary": "", "metrics": [{"label": "Refinance value", "value": "£3.85m"}],
         "inputs": [], "assumptions": [], "risks": [], "comps": None},
    ]
}


@pytest.fixture
def agent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, str]:
    monkeypatch.setattr(settings, "agent_api_key", KEY)
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    return {"X-API-Key": KEY}


def body(**overrides: object) -> dict:
    data = {"title": "Pushed", "price_pence": 100_000_00, "property_types": ["Consented Sites"],
            "outcode": "M1", "source_reference": "AN-1"}
    data.update(overrides)
    return data


@pytest.fixture
async def world(db: AsyncSession, login):
    operator = await make_user(db, Role.operator)
    partner = await make_user(db, Role.partner)
    investor = await make_user(db, Role.investor)
    await attribute(db, investor, partner)
    return {
        "operator": operator,
        "partner": partner,
        "as_operator": await login(operator),
        "as_partner": await login(partner),
        "as_investor": await login(investor),
    }


async def test_push_with_analysis_shows_on_detail(client, agent, world) -> None:
    created = await client.post("/agent/deals", headers=agent, json=body(analysis=ANALYSIS))
    assert created.status_code == 201
    detail = await world["as_operator"].get(f"/deals/{created.json()['deal_id']}")
    assert detail.status_code == 200
    assert detail.json()["analysis"] == STORED


async def test_push_without_analysis_is_null(client, agent, world) -> None:
    for i, extra in enumerate(({}, {"analysis": None})):
        created = await client.post("/agent/deals", headers=agent, json=body(source_reference=f"AN-{i}", **extra))
        assert created.status_code == 201
        detail = await world["as_operator"].get(f"/deals/{created.json()['deal_id']}")
        assert detail.json()["analysis"] is None


async def test_invalid_analysis_is_422_and_creates_nothing(client, agent, db: AsyncSession) -> None:
    bad = {"scenarios": [{"name": "X", "metrics": [{"label": "GDV", "value": ""}]}]}
    response = await client.post("/agent/deals", headers=agent, json=body(analysis=bad))
    assert response.status_code == 422
    assert ["body", "analysis", "scenarios", 0, "metrics", 0, "value"] in [
        e["loc"] for e in response.json()["detail"]
    ]
    empty = await client.post("/agent/deals", headers=agent, json=body(analysis={"scenarios": []}))
    assert empty.status_code == 422
    assert await db.scalar(select(func.count()).select_from(Deal)) == 0


async def test_list_has_no_analysis(client, agent, world) -> None:
    await client.post("/agent/deals", headers=agent, json=body(analysis=ANALYSIS))
    listed = (await world["as_operator"].get("/deals")).json()
    assert len(listed) == 1
    assert "analysis" not in listed[0]


async def test_visible_viewers_see_it_and_hidden_deals_stay_404(client, agent, world, db: AsyncSession) -> None:
    op = world["as_operator"]
    shown = (await client.post("/agent/deals", headers=agent, json=body(analysis=ANALYSIS))).json()["deal_id"]
    hidden = (
        await client.post(
            "/agent/deals",
            headers=agent,
            json=body(source_reference="AN-2", property_types=["Short Leases"], analysis=ANALYSIS),
        )
    ).json()["deal_id"]
    criteria = await op.patch(
        f"/partners/{world['partner'].id}/criteria", json={"property_type_tags": ["consented-sites"]}
    )
    assert criteria.status_code == 200
    for viewer in ("as_partner", "as_investor"):
        seen = await world[viewer].get(f"/deals/{shown}")
        assert seen.status_code == 200
        assert seen.json()["analysis"] == STORED
        assert (await world[viewer].get(f"/deals/{hidden}")).status_code == 404


async def test_operator_cannot_set_it_and_edits_keep_it(client, agent, world, db: AsyncSession) -> None:
    op = world["as_operator"]
    deal_id = (await client.post("/agent/deals", headers=agent, json=body(yield_pct="6.00", analysis=ANALYSIS))).json()["deal_id"]
    rejected = await op.patch(f"/deals/{deal_id}", json={"analysis": ANALYSIS})
    assert rejected.status_code == 422
    renamed = await op.patch(f"/deals/{deal_id}", json={"title": "Renamed"})
    assert renamed.status_code == 200
    assert "analysis" not in renamed.json()
    detail = (await op.get(f"/deals/{deal_id}")).json()
    assert detail["title"] == "Renamed"
    assert detail["analysis"] == STORED
    manual = await make_deal(db, world["operator"], source_reference=None)
    assert (await op.get(f"/deals/{manual.id}")).json()["analysis"] is None
    created = await op.post(
        "/deals",
        json={"title": "Manual", "price_pence": 100, "yield_pct": "5", "property_type_tags": ["short-leases"],
              "outcode": "M1", "analysis": ANALYSIS},
    )
    assert created.status_code == 422
