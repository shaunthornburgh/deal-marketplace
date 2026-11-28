import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PartnerProfile, Role
from tests.factories import make_user

PHONE = "07700 900123"


@pytest.fixture
def sent_emails(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    sent: list[str] = []

    async def record(to: str, subject: str, body: str) -> None:
        sent.append(to)

    monkeypatch.setattr("app.routers.invites.send_email", record)
    return sent


@pytest.fixture
async def landing(db: AsyncSession, login):
    owner = await make_user(db, Role.partner)
    rival = await make_user(db, Role.partner)
    slug = (await db.get(PartnerProfile, owner.id)).slug
    return {
        "slug": slug,
        "owner": await login(owner),
        "rival": await login(rival),
        "op": await login(await make_user(db, Role.operator)),
    }


async def _count(db: AsyncSession) -> int:
    return (await db.execute(text("SELECT count(*) FROM access_requests"))).scalar()


async def _submit(client: httpx.AsyncClient, slug: str, email: str) -> httpx.Response:
    return await client.post(
        f"/landing/{slug}/access-requests", json={"name": "Visitor", "email": email, "phone": PHONE}
    )


async def test_many_consecutive_submissions_succeed(db, client, landing) -> None:
    # F-10: a bound ON CONFLICT predicate started failing after ~5 executions (generic plan).
    for i in range(12):
        response = await _submit(client, landing["slug"], f"visitor{i}@test.example")
        assert response.status_code == 202, response.text
    assert await _count(db) == 12


async def test_duplicate_pending_request_is_silently_skipped(db, client, landing) -> None:
    for _ in range(3):
        assert (await _submit(client, landing["slug"], "repeat@test.example")).status_code == 202
    assert await _count(db) == 1


async def test_approve_and_dismiss_are_owner_only(db, client, landing, sent_emails) -> None:
    await _submit(client, landing["slug"], "first@test.example")
    await _submit(client, landing["slug"], "second@test.example")
    requests = {r["email"]: r["id"] for r in (await landing["owner"].get("/access-requests")).json()}
    first, second = requests["first@test.example"], requests["second@test.example"]

    assert (await landing["rival"].get("/access-requests")).json() == []
    assert (await landing["rival"].post(f"/access-requests/{first}/approve")).status_code == 404
    assert (await landing["op"].post(f"/access-requests/{first}/approve")).status_code == 403

    approved = await landing["owner"].post(f"/access-requests/{first}/approve")
    assert approved.status_code == 201
    assert sent_emails == ["first@test.example"]
    again = await landing["owner"].post(f"/access-requests/{first}/approve")
    assert (again.status_code, again.json()["detail"]) == (409, "request_not_pending")

    dismissed = await landing["owner"].post(f"/access-requests/{second}/dismiss")
    assert (dismissed.status_code, dismissed.json()["status"]) == (200, "dismissed")
