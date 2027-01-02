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
            "narrative": "Strong demand.\n\nShops let fast.",
            "exit_logic": "Refinance at 75% LTV.",
            "methodology": "Land Registry comparables.",
        },
        {"name": "  Develop and keep  ", "metrics": [{"label": "Refinance value", "value": "£3.85m"}]},
    ],
    "notes": "Figures are indicative.",
}
STORED = {
    "scenarios": [
        ANALYSIS["scenarios"][0],
        {"name": "Develop and keep", "summary": "", "metrics": [{"label": "Refinance value", "value": "£3.85m"}],
         "inputs": [], "assumptions": [], "risks": [], "comps": None,
         "narrative": "", "exit_logic": "", "methodology": ""},
    ],
    "notes": "Figures are indicative.",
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


# Feature 20: the analysis PDF.
def _jpeg() -> bytes:
    import io

    from PIL import Image as PILImage

    out = io.BytesIO()
    PILImage.new("RGB", (400, 300), (20, 120, 110)).save(out, "JPEG")
    return out.getvalue()


async def _deal_with_analysis(db: AsyncSession, operator, tags=None, photo: bytes | None = None) -> Deal:
    import uuid as uuid_mod

    from app.deals import photo_path
    from app.models import DealPhoto

    deal = await make_deal(db, operator, tags=tags or ["consented-sites"], source_reference=None)
    deal.analysis = STORED
    if photo is not None:
        photo_id = uuid_mod.uuid4()
        db.add(DealPhoto(id=photo_id, deal_id=deal.id, content_type="image/jpeg", filename=f"{photo_id}.jpg"))
        path = photo_path(deal.id, f"{photo_id}.jpg")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(photo)
    await db.commit()
    return deal


def _is_pdf(response, deal_id) -> bool:
    return (
        response.status_code == 200
        and response.headers["content-type"] == "application/pdf"
        and response.headers["content-disposition"] == f'attachment; filename="deal-{deal_id}-analysis.pdf"'
        and response.headers["cache-control"] == "private, no-store"
        and response.content.startswith(b"%PDF-")
    )


async def test_pdf_for_every_viewer_who_can_see_the_deal(world, agent, db: AsyncSession) -> None:
    deal = await _deal_with_analysis(db, world["operator"], photo=_jpeg())
    hidden = await _deal_with_analysis(db, world["operator"], tags=["short-leases"])
    criteria = await world["as_operator"].patch(
        f"/partners/{world['partner'].id}/criteria", json={"property_type_tags": ["consented-sites"]}
    )
    assert criteria.status_code == 200
    for viewer in ("as_operator", "as_partner", "as_investor"):
        assert _is_pdf(await world[viewer].get(f"/deals/{deal.id}/analysis.pdf"), deal.id), viewer
    for viewer in ("as_partner", "as_investor"):
        missing = await world[viewer].get(f"/deals/{hidden.id}/analysis.pdf")
        assert (missing.status_code, missing.json()["detail"]) == (404, "deal_not_found")


async def test_pdf_needs_an_analysis_and_a_session(client, world, db: AsyncSession) -> None:
    plain = await make_deal(db, world["operator"], source_reference=None)
    response = await world["as_operator"].get(f"/deals/{plain.id}/analysis.pdf")
    assert (response.status_code, response.json()["detail"]) == (404, "analysis_not_found")
    with_analysis = await _deal_with_analysis(db, world["operator"])
    assert (await client.get(f"/deals/{with_analysis.id}/analysis.pdf")).status_code == 401
    assert (await world["as_operator"].get("/deals/not-a-uuid/analysis.pdf")).status_code == 422


async def test_pdf_without_the_photo_file_still_builds(world, agent, db: AsyncSession) -> None:
    import shutil

    from app.deals import deal_upload_dir

    deal = await _deal_with_analysis(db, world["operator"], photo=_jpeg())
    shutil.rmtree(deal_upload_dir(deal.id))
    assert _is_pdf(await world["as_operator"].get(f"/deals/{deal.id}/analysis.pdf"), deal.id)
