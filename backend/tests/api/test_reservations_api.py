import asyncio
from datetime import datetime, timedelta

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Role
from tests.factories import activate, make_deal, make_user

pytestmark = pytest.mark.usefixtures("fake_payments")


@pytest.fixture
async def people(db: AsyncSession, login):
    operator = await make_user(db, Role.operator)
    alice = await make_user(db, Role.investor, "Alice Investor")
    bob = await make_user(db, Role.investor, "Bob Investor")
    partner = await make_user(db, Role.partner)
    return {
        "operator": operator,
        "op": await login(operator),
        "alice": await login(alice),
        "bob": await login(bob),
        "partner": await login(partner),
    }


async def _deal(db: AsyncSession, people, **kwargs):
    return str((await make_deal(db, people["operator"], **kwargs)).id)


async def _scalar(db: AsyncSession, sql: str, **params):
    return (await db.execute(text(sql), params)).scalar()


async def test_reserve_shows_holder_and_redacts_reserver(db, people) -> None:
    deal = await _deal(db, people)
    response = await people["alice"].post(f"/deals/{deal}/reservation")
    assert response.status_code == 201
    assert response.json()["status"] == "reserved"
    await activate(db, deal)

    mine = (await people["alice"].get(f"/deals/{deal}")).json()
    assert mine["status"] == "reserved"
    assert mine["reservation"]["status"] == "active"
    assert mine["reservation"]["is_mine"] is True
    assert mine["reservation"]["reserved_by"] is None
    expires = datetime.fromisoformat(mine["reservation"]["expires_at"])
    left = await _scalar(db, "SELECT CAST(:e AS timestamptz) - now()", e=expires)
    assert timedelta(hours=71, minutes=59) < left <= timedelta(hours=72)

    for viewer in ("bob", "partner"):
        other = (await people[viewer].get(f"/deals/{deal}")).json()
        assert other["reservation"] == {"status": "active", "expires_at": mine["reservation"]["expires_at"], "is_mine": False, "reserved_by": None}

    operator_view = (await people["op"].get(f"/deals/{deal}")).json()["reservation"]["reserved_by"]
    assert operator_view["name"] == "Alice Investor"
    listed = [d for d in (await people["bob"].get("/deals")).json() if d["id"] == deal][0]
    assert listed["reservation"]["reserved_by"] is None


async def test_reserve_rejections(db, people) -> None:
    deal, other = await _deal(db, people), await _deal(db, people)
    assert (await people["alice"].post(f"/deals/{deal}/reservation")).status_code == 201
    taken = await people["bob"].post(f"/deals/{deal}/reservation")
    assert (taken.status_code, taken.json()["detail"]) == (409, "deal_not_available")
    busy = await people["alice"].post(f"/deals/{other}/reservation")
    assert (busy.status_code, busy.json()["detail"]) == (409, "already_reserving")


async def test_cancel_starts_cooldown(db, people) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    await activate(db, deal)
    not_theirs = await people["bob"].delete(f"/deals/{deal}/reservation")
    assert (not_theirs.status_code, not_theirs.json()["detail"]) == (404, "reservation_not_found")
    assert (await people["alice"].delete(f"/deals/{deal}/reservation")).status_code == 204
    assert (await people["alice"].get(f"/deals/{deal}")).json()["status"] == "available"

    again = await people["alice"].post(f"/deals/{deal}/reservation")
    assert again.status_code == 409
    assert again.json()["detail"] == "cooldown"
    ended = await _scalar(db, "SELECT ended_at FROM reservations WHERE status = 'cancelled'")
    assert datetime.fromisoformat(again.json()["retry_after"]) == ended + timedelta(hours=24)
    assert (await people["bob"].post(f"/deals/{deal}/reservation")).status_code == 201


async def test_release_has_no_cooldown_and_sell_is_final(db, people) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    await activate(db, deal)
    released = await people["op"].post(f"/deals/{deal}/reservation/release")
    assert (released.status_code, released.json()["status"]) == (200, "available")
    assert (await people["alice"].post(f"/deals/{deal}/reservation")).status_code == 201
    await activate(db, deal)

    sold = await people["op"].post(f"/deals/{deal}/sell")
    assert (sold.status_code, sold.json()["status"], sold.json()["reservation_status"]) == (200, "sold", "completed")
    for call in (
        people["bob"].post(f"/deals/{deal}/reservation"),
        people["op"].post(f"/deals/{deal}/reservation/release"),
        people["op"].post(f"/deals/{deal}/sell"),
        people["op"].delete(f"/deals/{deal}"),
    ):
        assert (await call).status_code == 409


async def test_delete_locked_while_reserved(db, people) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    locked = await people["op"].delete(f"/deals/{deal}")
    assert (locked.status_code, locked.json()["detail"]) == (409, "deal_locked")
    available = await _deal(db, people)
    assert (await people["op"].delete(f"/deals/{available}")).status_code == 204


async def test_lazy_expiry_on_next_read(db, people) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    await activate(db, deal)
    await db.execute(text("UPDATE reservations SET expires_at = now() - interval '1 minute'"))
    await db.commit()

    listed = [d for d in (await people["bob"].get("/deals")).json() if d["id"] == deal][0]
    assert (listed["status"], listed["reservation"]) == ("available", None)
    row = (await db.execute(text("SELECT status, ended_at = expires_at FROM reservations"))).one()
    assert tuple(row) == ("expired", True)
    assert (await people["alice"].post(f"/deals/{deal}/reservation")).json()["detail"] == "cooldown"


async def test_role_guards(db, people) -> None:
    deal = await _deal(db, people)
    for viewer in ("partner", "op"):
        assert (await people[viewer].post(f"/deals/{deal}/reservation")).status_code == 403
    await people["alice"].post(f"/deals/{deal}/reservation")
    for path in (f"/deals/{deal}/reservation/release", f"/deals/{deal}/sell"):
        assert (await people["bob"].post(path)).status_code == 403
        assert (await people["partner"].post(path)).status_code == 403


async def test_concurrent_reserves_have_one_winner(db, people) -> None:
    deal = await _deal(db, people)
    calls = [people[name].post(f"/deals/{deal}/reservation") for name in ("alice", "bob") * 5]
    responses = await asyncio.gather(*calls)
    codes = [r.status_code for r in responses]
    # One new hold; the winner's own later calls may resume it (200), everyone else gets 409.
    assert codes.count(201) == 1 and set(codes) <= {200, 201, 409}
    winner = codes.index(201) % 2
    assert all(code == 409 for i, code in enumerate(codes) if i % 2 != winner)
    assert await _scalar(db, "SELECT count(*) FROM reservations WHERE status = 'pending'") == 1


async def test_one_investor_cannot_hold_two_deals_via_race(db, people) -> None:
    deals = [await _deal(db, people) for _ in range(3)]
    responses = await asyncio.gather(*(people["alice"].post(f"/deals/{d}/reservation") for d in deals))
    assert sorted(r.status_code for r in responses) == [201, 409, 409]
    assert await _scalar(db, "SELECT count(*) FROM reservations WHERE status = 'pending'") == 1


async def test_reserve_and_delete_never_both_succeed(db, people) -> None:
    outcomes: set[tuple[int, int]] = set()
    for i in range(30):
        deal = await _deal(db, people, title=f"Race {i}")
        investor = people[("alice", "bob")[i % 2]]
        reserve_call = investor.post(f"/deals/{deal}/reservation")
        reserved, deleted = await asyncio.gather(reserve_call, people["op"].delete(f"/deals/{deal}"))
        outcomes.add((reserved.status_code, deleted.status_code))
        assert (reserved.status_code, deleted.status_code) != (201, 204)
        if reserved.status_code == 201:
            assert (await investor.delete(f"/deals/{deal}/reservation")).status_code == 204
    assert outcomes <= {(201, 409), (404, 204), (409, 204)}
    orphans = await _scalar(
        db, "SELECT count(*) FROM reservations r LEFT JOIN deals d ON d.id = r.deal_id WHERE d.id IS NULL"
    )
    assert orphans == 0


async def _lock_waiters(expected: int) -> None:
    """Wait until `expected` backends in the test database are blocked on a lock."""
    from app.db import SessionLocal

    async with SessionLocal() as probe:
        for _ in range(200):
            waiting = (
                await probe.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity "
                        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
                    )
                )
            ).scalar()
            if waiting >= expected:
                return
            await asyncio.sleep(0.01)
    raise AssertionError(f"expected {expected} lock waiters")


@pytest.mark.parametrize("first", ["reserve", "delete"])
async def test_reserve_and_delete_queued_on_a_held_row_lock(db, people, first: str) -> None:
    """Deterministic version of the F-14 race: both requests queue behind a lock we hold."""
    from app.db import SessionLocal

    deal = await _deal(db, people)
    requests = {
        "reserve": lambda: people["alice"].post(f"/deals/{deal}/reservation"),
        "delete": lambda: people["op"].delete(f"/deals/{deal}"),
    }
    second = "delete" if first == "reserve" else "reserve"

    async with SessionLocal() as holder:
        await holder.execute(text("SELECT 1 FROM deals WHERE id = :id FOR UPDATE"), {"id": deal})
        first_task = asyncio.create_task(requests[first]())
        await _lock_waiters(1)
        second_task = asyncio.create_task(requests[second]())
        if first == "reserve":
            # The delete only blocks once it reaches the row; give it time to read the deal first.
            await asyncio.sleep(0.2)
        else:
            await _lock_waiters(1)
        await holder.commit()
        results = {first: await first_task, second: await second_task}

    codes = (results["reserve"].status_code, results["delete"].status_code)
    assert codes != (201, 204), "a reservation was granted and then cascade-deleted"
    expected = {(201, 409)} if first == "reserve" else {(404, 204), (409, 204)}
    assert codes in expected
