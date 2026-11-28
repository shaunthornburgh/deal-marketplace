import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Role
from tests.factories import make_deal, make_user


async def test_health(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_deals_require_sign_in(client: httpx.AsyncClient) -> None:
    assert (await client.get("/deals")).status_code == 401


async def test_signed_in_investor_lists_deals(db: AsyncSession, login) -> None:
    operator = await make_user(db, Role.operator)
    investor = await make_user(db, Role.investor)
    deal = await make_deal(db, operator, title="Smoke deal")
    response = await (await login(investor)).get("/deals")
    assert response.status_code == 200
    assert [d["id"] for d in response.json()] == [str(deal.id)]
