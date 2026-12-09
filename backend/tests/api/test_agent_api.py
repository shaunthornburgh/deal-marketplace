"""Feature 13: agent publish flow (POST /agent/deals)."""
import asyncio
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Deal, DealOrigin, DealPhoto, Role
from app.photo_fetch import PhotoFetchError
from app.routers import agent as agent_router
from tests.factories import make_deal, make_user

KEY = "test-agent-key"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
HEADERS = {"X-API-Key": KEY}


@pytest.fixture
def uploads(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(settings, "agent_api_key", KEY)
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    return tmp_path


@pytest.fixture
def photos(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """URL -> (bytes, content_type) or a PhotoFetchError reason string."""
    responses: dict[str, object] = {}
    fetched: list[str] = []

    async def fake_fetch(url: str, **_: object):
        fetched.append(url)
        result = responses.get(url, (PNG, "image/png"))
        if isinstance(result, str):
            raise PhotoFetchError(result)
        return result

    monkeypatch.setattr(agent_router, "fetch_photo", fake_fetch)
    responses["_fetched"] = fetched
    return responses


def payload(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "title": "Mill Lane consented site",
        "price_pence": 250_000_00,
        "yield_pct": "7.25",
        "property_types": ["consented-sites"],
        "outcode": "m1",
        "analysis_summary": "Planning granted for 6 units.",
        "source_reference": "TRELLO-123",
        "photo_urls": [],
    }
    body.update(overrides)
    return body


async def _deal_count(db: AsyncSession) -> int:
    return await db.scalar(select(func.count()).select_from(Deal))


async def test_push_creates_available_agent_deal_with_photos(client, db, login, uploads, photos) -> None:
    photos["https://img.example.com/b.jpg"] = (JPEG, "image/jpeg")
    response = await client.post(
        "/agent/deals",
        headers=HEADERS,
        json=payload(photo_urls=["https://img.example.com/a.png", "https://img.example.com/b.jpg"]),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["url"] == f"{settings.frontend_base_url}/deals/{body['deal_id']}"

    deal = await db.scalar(select(Deal).where(Deal.id == body["deal_id"]))
    assert deal.origin == DealOrigin.agent
    assert deal.created_by_id is None
    assert deal.status.value == "available"
    assert str(deal.yield_pct) == "7.25"
    assert deal.outcode == "M1"
    assert deal.source_reference == "TRELLO-123"

    rows = (await db.scalars(select(DealPhoto).where(DealPhoto.deal_id == deal.id))).all()
    assert sorted(r.content_type for r in rows) == ["image/jpeg", "image/png"]
    stored = {p.read_bytes() for p in (uploads / str(deal.id)).iterdir()}
    assert stored == {PNG, JPEG}

    operator = await make_user(db, Role.operator)
    # The operator sees it in the list and can load its photos.
    as_operator = await login(operator)
    listed = await as_operator.get("/deals")
    match = [d for d in listed.json() if d["id"] == body["deal_id"]]
    assert match and match[0]["origin"] == "agent"
    photo = await as_operator.get(f"/deals/{deal.id}/photos/{rows[0].id}")
    assert photo.status_code == 200
    assert photo.content == (PNG if rows[0].content_type == "image/png" else JPEG)


async def test_yield_is_optional(client, db, uploads, photos) -> None:
    body = payload()
    del body["yield_pct"]
    response = await client.post("/agent/deals", headers=HEADERS, json=body)
    assert response.status_code == 201
    deal = await db.scalar(select(Deal).where(Deal.id == response.json()["deal_id"]))
    assert deal.yield_pct is None


async def test_display_names_normalise_to_slugs(client, db, uploads, photos) -> None:
    response = await client.post(
        "/agent/deals",
        headers=HEADERS,
        json=payload(property_types=["Residential Blocks", "permitted_development", " Consented sites "]),
    )
    assert response.status_code == 201
    deal = await db.scalar(select(Deal).where(Deal.id == response.json()["deal_id"]))
    assert deal.property_type_tags == ["consented-sites", "permitted-development", "residential-blocks"]


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}, {"X-API-Key": ""}])
async def test_missing_or_wrong_key_is_401(client, db, uploads, photos, headers) -> None:
    response = await client.post("/agent/deals", headers=headers, json=payload())
    assert response.status_code == 401
    assert response.json() == {"detail": "invalid_api_key"}
    assert await _deal_count(db) == 0


async def test_unconfigured_key_is_503(client, db, monkeypatch, photos) -> None:
    monkeypatch.setattr(settings, "agent_api_key", "")
    response = await client.post("/agent/deals", headers={"X-API-Key": ""}, json=payload())
    assert response.status_code == 503
    assert response.json() == {"detail": "agents_not_configured"}


async def test_key_is_checked_before_validation(client, uploads, photos) -> None:
    response = await client.post("/agent/deals", json={"nonsense": True})
    assert response.status_code == 401


async def test_session_cookie_alone_is_refused(login, db, uploads, photos) -> None:
    operator = await make_user(db, Role.operator)
    as_operator = await login(operator)
    response = await as_operator.post("/agent/deals", json=payload())
    assert response.status_code == 401


@pytest.mark.parametrize(
    "overrides",
    [
        {"photo_urls": [f"https://img.example.com/{i}.png" for i in range(21)]},
        {"property_types": ["castles"]},
        {"property_types": []},
        {"source_reference": "   "},
        {"price_pence": 0},
        {"outcode": "NOT AN OUTCODE"},
        {"unexpected": "field"},
    ],
)
async def test_invalid_payload_is_422(client, db, uploads, photos, overrides) -> None:
    response = await client.post("/agent/deals", headers=HEADERS, json=payload(**overrides))
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert await _deal_count(db) == 0


async def test_missing_source_reference_is_422(client, db, uploads, photos) -> None:
    body = payload()
    del body["source_reference"]
    response = await client.post("/agent/deals", headers=HEADERS, json=body)
    assert response.status_code == 422


async def test_duplicate_source_reference_is_409_with_existing_id(client, db, uploads, photos) -> None:
    first = await client.post("/agent/deals", headers=HEADERS, json=payload())
    photos["_fetched"].clear()
    second = await client.post(
        "/agent/deals", headers=HEADERS, json=payload(title="Different", photo_urls=["https://x.example/a.png"])
    )
    assert second.status_code == 409
    assert second.json() == {"detail": "duplicate_source_reference", "deal_id": first.json()["deal_id"]}
    assert photos["_fetched"] == []  # Duplicates are rejected before any download.
    assert await _deal_count(db) == 1


async def test_manual_deal_with_same_reference_does_not_block_agent(client, db, uploads, photos) -> None:
    operator = await make_user(db, Role.operator)
    await make_deal(db, operator, source_reference="TRELLO-123")
    response = await client.post("/agent/deals", headers=HEADERS, json=payload())
    assert response.status_code == 201


async def test_concurrent_duplicates_create_one_deal(client, db, uploads, photos) -> None:
    results = await asyncio.gather(
        *(client.post("/agent/deals", headers=HEADERS, json=payload(photo_urls=["https://x.example/a.png"])) for _ in range(4))
    )
    statuses = sorted(r.status_code for r in results)
    assert statuses.count(201) == 1
    assert statuses.count(409) == 3
    created = next(r for r in results if r.status_code == 201).json()["deal_id"]
    assert all(r.json()["deal_id"] == created for r in results if r.status_code == 409)
    assert await _deal_count(db) == 1
    assert [p.name for p in uploads.iterdir()] == [created]


async def test_photo_failure_creates_nothing(client, db, uploads, photos) -> None:
    photos["https://img.example.com/bad.png"] = "unsupported_image"
    response = await client.post(
        "/agent/deals",
        headers=HEADERS,
        json=payload(photo_urls=["https://img.example.com/ok.png", "https://img.example.com/bad.png"]),
    )
    assert response.status_code == 422
    assert response.json() == {
        "detail": "photo_failed",
        "index": 1,
        "url": "https://img.example.com/bad.png",
        "reason": "unsupported_image",
    }
    assert await _deal_count(db) == 0
    assert await db.scalar(select(func.count()).select_from(DealPhoto)) == 0
    assert list(uploads.iterdir()) == []


async def test_pre_check_transaction_is_closed_before_downloads(client, db, uploads, photos, monkeypatch) -> None:
    """F-30: no database transaction is held open while photos download."""
    from sqlalchemy import text

    from app.db import SessionLocal

    states: list[int] = []

    async def fake_fetch(url: str, **_: object):
        async with SessionLocal() as probe:
            states.append(
                await probe.scalar(
                    text(
                        "select count(*) from pg_stat_activity where datname = current_database() "
                        "and state = 'idle in transaction' and pid <> pg_backend_pid()"
                    )
                )
            )
        return (PNG, "image/png")

    monkeypatch.setattr(agent_router, "fetch_photo", fake_fetch)
    await db.commit()  # The fixture's own session must not count.
    response = await client.post("/agent/deals", headers=HEADERS, json=payload(photo_urls=["https://x.example/a.png"]))
    assert response.status_code == 201
    assert states == [0]


async def test_operator_edit_to_another_agent_reference_is_field_error(client, db, login, uploads, photos) -> None:
    """F-29: the agent source-reference index answers as a 422 field error, not a 500."""
    first = await client.post("/agent/deals", headers=HEADERS, json=payload(source_reference="A"))
    second = await client.post("/agent/deals", headers=HEADERS, json=payload(source_reference="B"))
    as_operator = await login(await make_user(db, Role.operator))
    response = await as_operator.patch(f"/deals/{second.json()['deal_id']}", json={"source_reference": "A"})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "source_reference"]
    assert response.json()["detail"][0]["type"] == "duplicate_source_reference"
    unchanged = await as_operator.get(f"/deals/{second.json()['deal_id']}")
    assert unchanged.json()["source_reference"] == "B"
    assert first.status_code == 201
