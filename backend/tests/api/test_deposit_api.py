"""Reserve with a Stripe deposit hold: pending holds, resume, lapse, capture and release (feature 8)."""

from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Role
from tests.factories import activate, make_deal, make_user


@pytest.fixture
async def people(db: AsyncSession, login):
    operator = await make_user(db, Role.operator)
    return {
        "operator": operator,
        "op": await login(operator),
        "alice": await login(await make_user(db, Role.investor, "Alice Investor")),
        "bob": await login(await make_user(db, Role.investor, "Bob Investor")),
    }


async def _deal(db: AsyncSession, people, **kwargs) -> str:
    return str((await make_deal(db, people["operator"], **kwargs)).id)


async def _row(db: AsyncSession, sql: str = "SELECT status, deposit_status FROM reservations"):
    return tuple((await db.execute(text(sql))).one())


async def _rows(db: AsyncSession) -> int:
    return (await db.execute(text("SELECT count(*) FROM reservations"))).scalar_one()


async def test_reserve_creates_pending_hold_and_checkout(db, people, fake_payments) -> None:
    deal = await _deal(db, people, title="Mill conversion")
    response = await people["alice"].post(f"/deals/{deal}/reservation")
    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["reservation_status"]) == ("reserved", "pending")
    assert body["checkout_url"] == "https://checkout.stripe.test/cs_test_1"

    created = fake_payments.called("create_checkout")[0]
    assert created["title"] == "Mill conversion" and str(created["deal_id"]) == deal
    held_for = await db.scalar(text("SELECT expires_at - created_at FROM reservations"))
    assert held_for == timedelta(minutes=35)
    assert created["expires_at"] - (await db.scalar(text("SELECT created_at FROM reservations"))) == timedelta(minutes=31)
    assert await _row(db, "SELECT status, deposit_status, stripe_checkout_session_id FROM reservations") == (
        "pending", "pending", "cs_test_1"
    )

    seen = (await people["alice"].get(f"/deals/{deal}")).json()
    assert (seen["status"], seen["reservation"]["status"], seen["reservation"]["is_mine"]) == ("reserved", "pending", True)
    taken = await people["bob"].post(f"/deals/{deal}/reservation")
    assert (taken.status_code, taken.json()["detail"]) == (409, "deal_not_available")


async def test_payments_not_configured(db, people, fake_payments) -> None:
    fake_payments.configured = False
    deal = await _deal(db, people)
    response = await people["alice"].post(f"/deals/{deal}/reservation")
    assert (response.status_code, response.json()["detail"]) == (503, "payments_unavailable")
    assert await _rows(db) == 0
    assert (await people["alice"].get(f"/deals/{deal}")).json()["status"] == "available"


async def test_checkout_failure_rolls_back(db, people, fake_payments) -> None:
    fake_payments.fail.add("create_checkout")
    deal = await _deal(db, people)
    response = await people["alice"].post(f"/deals/{deal}/reservation")
    assert (response.status_code, response.json()["detail"]) == (502, "payment_provider_error")
    assert await _rows(db) == 0
    assert (await people["alice"].get(f"/deals/{deal}")).json()["status"] == "available"


async def test_resume_returns_same_hold(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    first = (await people["alice"].post(f"/deals/{deal}/reservation")).json()
    again = await people["alice"].post(f"/deals/{deal}/reservation")
    assert again.status_code == 200
    assert again.json()["checkout_url"] == first["checkout_url"]
    assert again.json()["expires_at"] == first["expires_at"]
    assert await _rows(db) == 1

    fake_payments.sessions["cs_test_1"] = "complete"  # Paid, webhook not yet arrived.
    paid = await people["alice"].post(f"/deals/{deal}/reservation")
    assert paid.status_code == 200 and paid.json()["checkout_url"].endswith(f"/deals/{deal}?reserve=success")


async def test_resume_after_session_expired_starts_afresh(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    fake_payments.sessions["cs_test_1"] = "expired"
    again = await people["alice"].post(f"/deals/{deal}/reservation")
    assert again.status_code == 201
    assert again.json()["checkout_url"].endswith("cs_test_2")
    statuses = (await db.execute(text("SELECT status FROM reservations ORDER BY created_at, status"))).scalars().all()
    assert sorted(statuses) == ["abandoned", "pending"]


async def test_resume_provider_error(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    fake_payments.fail.add("checkout_url")
    response = await people["alice"].post(f"/deals/{deal}/reservation")
    assert (response.status_code, response.json()["detail"]) == (502, "payment_provider_error")
    assert await _row(db, "SELECT status FROM reservations") == ("pending",)


async def test_pending_hold_lapses_without_cooldown(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    await db.execute(text("UPDATE reservations SET expires_at = now() - interval '1 second'"))
    await db.commit()
    seen = (await people["bob"].get(f"/deals/{deal}")).json()
    assert (seen["status"], seen["reservation"]) == ("available", None)
    assert await _row(db, "SELECT status, ended_at = expires_at FROM reservations") == ("abandoned", True)
    assert (await people["alice"].post(f"/deals/{deal}/reservation")).status_code == 201
    assert fake_payments.called("void") == []


async def test_cancel_pending_is_abandoned_without_cooldown(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    assert (await people["bob"].delete(f"/deals/{deal}/reservation")).status_code == 404
    assert (await people["alice"].delete(f"/deals/{deal}/reservation")).status_code == 204
    assert await _row(db) == ("abandoned", "pending")
    assert fake_payments.called("expire_checkout") == ["cs_test_1"]
    assert (await people["alice"].get(f"/deals/{deal}")).json()["status"] == "available"
    assert (await people["alice"].post(f"/deals/{deal}/reservation")).status_code == 201


async def test_operator_actions_wait_for_payment(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    for path in (f"/deals/{deal}/reservation/release", f"/deals/{deal}/sell"):
        response = await people["op"].post(path)
        assert (response.status_code, response.json()["detail"]) == (409, "no_active_reservation")
    operator_view = (await people["op"].get(f"/deals/{deal}")).json()["reservation"]
    assert (operator_view["status"], operator_view["reserved_by"]["name"]) == ("pending", "Alice Investor")


async def test_sell_captures_deposit(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    intent = await activate(db, deal)
    sold = await people["op"].post(f"/deals/{deal}/sell")
    assert (sold.status_code, sold.json()["status"]) == (200, "sold")
    assert fake_payments.called("capture") == [intent]
    assert await _row(db) == ("completed", "captured")
    assert fake_payments.called("void") == []


async def test_capture_failure_changes_nothing(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    await activate(db, deal)
    fake_payments.fail.add("capture")
    response = await people["op"].post(f"/deals/{deal}/sell")
    assert (response.status_code, response.json()["detail"]) == (502, "payment_provider_error")
    assert await _row(db) == ("active", "held")
    assert (await people["op"].get(f"/deals/{deal}")).json()["status"] == "reserved"


@pytest.mark.parametrize("ending", ["cancel", "release", "expiry"])
async def test_ending_an_active_reservation_voids_the_hold(db, people, fake_payments, ending: str) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    intent = await activate(db, deal)
    if ending == "cancel":
        assert (await people["alice"].delete(f"/deals/{deal}/reservation")).status_code == 204
    elif ending == "release":
        assert (await people["op"].post(f"/deals/{deal}/reservation/release")).status_code == 200
    else:
        await db.execute(text("UPDATE reservations SET expires_at = now() - interval '1 second'"))
        await db.commit()
        await people["bob"].get("/deals")
    assert fake_payments.called("void") == [intent]
    status = {"cancel": "cancelled", "release": "released", "expiry": "expired"}[ending]
    assert await _row(db) == (status, "released")


async def test_void_failure_is_retried_later(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    await people["alice"].post(f"/deals/{deal}/reservation")
    intent = await activate(db, deal)
    fake_payments.fail.add("void")
    assert (await people["op"].post(f"/deals/{deal}/reservation/release")).status_code == 200
    assert await _row(db) == ("released", "held")

    fake_payments.fail.clear()
    await people["bob"].get("/deals")
    assert fake_payments.called("void") == [intent, intent]
    assert await _row(db) == ("released", "released")


async def test_legacy_reservation_without_deposit(db, people, fake_payments) -> None:
    deal = await _deal(db, people)
    await db.execute(
        text(
            "INSERT INTO reservations (id, deal_id, investor_id, status, created_at, expires_at) "
            "SELECT gen_random_uuid(), CAST(:deal AS uuid), id, 'active', now(), now() + interval '72 hours' "
            "FROM users WHERE name = 'Alice Investor'"
        ),
        {"deal": deal},
    )
    await db.execute(text("UPDATE deals SET status = 'reserved' WHERE id = CAST(:deal AS uuid)"), {"deal": deal})
    await db.commit()
    assert (await people["op"].post(f"/deals/{deal}/sell")).status_code == 200
    assert await _row(db) == ("completed", None)
    assert fake_payments.calls == []


async def _two_ended_holds(db: AsyncSession, people) -> list[str]:
    """Two released reservations whose holds are still `held`, oldest first."""
    intents = []
    for investor in ("alice", "bob"):
        deal = await _deal(db, people)
        await people[investor].post(f"/deals/{deal}/reservation")
        intents.append(await activate(db, deal))
        await db.execute(text("UPDATE reservations SET deposit_status = 'pending' WHERE stripe_payment_intent_id = :pi"), {"pi": intents[-1]})
        await db.commit()
        assert (await people["op"].post(f"/deals/{deal}/reservation/release")).status_code == 200
    # Both ended with their deposit marked pending so release skipped them; make both held, oldest first.
    await db.execute(text("UPDATE reservations SET deposit_status = 'held'"))
    await db.execute(
        text("UPDATE reservations SET ended_at = ended_at - interval '1 hour' WHERE stripe_payment_intent_id = :pi"),
        {"pi": intents[0]},
    )
    await db.commit()
    return intents


async def _deposits(db: AsyncSession) -> dict[str, str]:
    rows = await db.execute(text("SELECT stripe_payment_intent_id, deposit_status FROM reservations"))
    return {pi: status for pi, status in rows.all()}


async def test_one_unvoidable_hold_does_not_block_the_rest(db, people, fake_payments) -> None:
    from app.payments import PaymentError

    first, second = await _two_ended_holds(db, people)
    fake_payments.void_errors[first] = PaymentError("resource_missing")
    await people["bob"].get("/deals")
    assert await _deposits(db) == {first: "held", second: "released"}


async def test_unreachable_stripe_stops_the_sweep(db, people, fake_payments) -> None:
    from app.payments import PaymentUnavailable

    first, second = await _two_ended_holds(db, people)
    fake_payments.void_errors[first] = PaymentUnavailable("timed out")
    await people["bob"].get("/deals")
    assert fake_payments.called("void") == [first]
    assert await _deposits(db) == {first: "held", second: "held"}


async def test_already_captured_hold_leaves_the_sweep(db, people, fake_payments) -> None:
    from app.payments import DepositCaptured

    first, second = await _two_ended_holds(db, people)
    fake_payments.void_errors[first] = DepositCaptured(first)
    await people["bob"].get("/deals")
    assert await _deposits(db) == {first: "captured", second: "released"}
    fake_payments.calls.clear()
    await people["bob"].get("/deals")
    assert fake_payments.called("void") == []
