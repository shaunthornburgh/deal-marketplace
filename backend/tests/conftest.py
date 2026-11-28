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
