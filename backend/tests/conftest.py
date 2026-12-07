"""Shared fixtures. Database tests run against a separate `deal_test` database.

DATABASE_URL is switched to the test database before any `app` module is imported, so
the app's engine and Alembic never point at the dev database.
"""

import asyncio
import os
import subprocess
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

import pytest

DEV_DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://deal:deal@localhost:5433/deal")
TEST_DATABASE = "deal_test"
TEST_DATABASE_URL = f"{DEV_DATABASE_URL.rpartition('/')[0]}/{TEST_DATABASE}"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import asyncpg  # noqa: E402
import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.db import Base, SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from tests.factories import new_session_token  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent
APP_TABLES = ", ".join(table.name for table in Base.metadata.sorted_tables)


async def _ensure_database() -> None:
    admin_dsn = DEV_DATABASE_URL.replace("+asyncpg", "").rpartition("/")[0] + "/postgres"
    conn = await asyncpg.connect(admin_dsn)
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", TEST_DATABASE):
            await conn.execute(f'CREATE DATABASE "{TEST_DATABASE}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def _test_database() -> None:
    assert TEST_DATABASE_URL.endswith(f"/{TEST_DATABASE}")
    asyncio.run(_ensure_database())
    # Alembic's env.py runs its own event loop, so migrate in a subprocess.
    subprocess.run(
        ["alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        check=True,
        capture_output=True,
    )


@pytest.fixture
async def db(_test_database: None) -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        await session.execute(text(f"TRUNCATE {APP_TABLES} RESTART IDENTITY CASCADE"))
        await session.commit()
        yield session


@pytest.fixture
async def client(db: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as anon:
        yield anon


@pytest.fixture
async def login(db: AsyncSession) -> AsyncIterator[Callable[[User], Awaitable[httpx.AsyncClient]]]:
    """Return an API client signed in as `user` (a session row is created directly)."""
    clients: list[httpx.AsyncClient] = []

    async def _login(user: User) -> httpx.AsyncClient:
        token = await new_session_token(db, user)
        signed_in = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            cookies={"session": token},
        )
        clients.append(signed_in)
        return signed_in

    yield _login
    for signed_in in clients:
        await signed_in.aclose()


class FakePayments:
    """Stands in for app.payments: records calls and can be told to fail. No test calls Stripe."""

    def __init__(self) -> None:
        self.configured = True
        self.calls: list[tuple[str, object]] = []
        self.sessions: dict[str, str] = {}  # session id -> "open" | "complete" | "expired"
        self.intent_status = "requires_capture"
        self.fail: set[str] = set()
        self.void_errors: dict[str, Exception] = {}  # payment intent id -> error raised by void

    def _record(self, name: str, arg: object) -> None:
        self.calls.append((name, arg))
        if name in self.fail:
            from app.payments import PaymentError

            raise PaymentError(f"{name} failed")

    def called(self, name: str) -> list[object]:
        return [arg for call, arg in self.calls if call == name]

    def payments_configured(self) -> bool:
        return self.configured

    async def create_checkout(self, reservation_id, deal_id, deal_title, expires_at):
        self._record("create_checkout", {"reservation_id": reservation_id, "deal_id": deal_id, "title": deal_title, "expires_at": expires_at})
        session_id = f"cs_test_{len(self.sessions) + 1}"
        self.sessions[session_id] = "open"
        return session_id, f"https://checkout.stripe.test/{session_id}"

    async def checkout_url(self, session_id, deal_id):
        self._record("checkout_url", session_id)
        state = self.sessions.get(session_id, "expired")
        if state == "open":
            return f"https://checkout.stripe.test/{session_id}"
        if state == "complete":
            return f"http://localhost:3000/deals/{deal_id}?reserve=success"
        return None

    async def expire_checkout(self, session_id):
        self.calls.append(("expire_checkout", session_id))
        self.sessions[session_id] = "expired"

    async def payment_intent_status(self, payment_intent_id):
        self._record("payment_intent_status", payment_intent_id)
        return self.intent_status

    async def void(self, payment_intent_id):
        self._record("void", payment_intent_id)
        if payment_intent_id in self.void_errors:
            raise self.void_errors[payment_intent_id]

    async def capture(self, payment_intent_id):
        self._record("capture", payment_intent_id)


@pytest.fixture
def fake_payments(monkeypatch: pytest.MonkeyPatch) -> FakePayments:
    from app import payments

    fake = FakePayments()
    for name in ("payments_configured", "create_checkout", "checkout_url", "expire_checkout", "payment_intent_status", "void", "capture"):
        monkeypatch.setattr(payments, name, getattr(fake, name))
    return fake
