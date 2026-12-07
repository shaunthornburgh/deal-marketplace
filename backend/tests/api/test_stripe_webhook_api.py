"""POST /stripe/webhook: signature check and Checkout Session events (feature 8)."""

import hashlib
import hmac
import json
import time

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Role
from tests.factories import make_deal, make_user

SECRET = "whsec_test_feature8"


@pytest.fixture(autouse=True)
def webhook_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "stripe_webhook_secret", SECRET)


def _signed(payload: bytes, secret: str = SECRET, at: int | None = None) -> dict[str, str]:
    ts = at if at is not None else int(time.time())
    digest = hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return {"stripe-signature": f"t={ts},v1={digest}", "content-type": "application/json"}


def _event(kind: str, session_id: str, payment_intent: str | None = "pi_1") -> bytes:
    obj = {"id": session_id, "object": "checkout.session", "payment_intent": payment_intent}
    return json.dumps({"id": "evt_1", "type": kind, "data": {"object": obj}}).encode()


async def _post(client, payload: bytes, headers: dict[str, str] | None = None):
    return await client.post("/stripe/webhook", content=payload, headers=headers if headers is not None else _signed(payload))


@pytest.fixture
async def pending(db: AsyncSession, login, fake_payments):
    operator = await make_user(db, Role.operator)
    alice = await login(await make_user(db, Role.investor, "Alice Investor"))
    deal = str((await make_deal(db, operator)).id)
    assert (await alice.post(f"/deals/{deal}/reservation")).status_code == 201
    return {"deal": deal, "alice": alice, "op": await login(operator)}


async def _state(db: AsyncSession):
    row = (
        await db.execute(
            text(
                "SELECT r.status, r.deposit_status, r.stripe_payment_intent_id, d.status, r.expires_at - now() "
                "FROM reservations r JOIN deals d ON d.id = r.deal_id ORDER BY r.created_at DESC LIMIT 1"
            )
        )
    ).one()
    return tuple(row)


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"stripe-signature": "t=1,v1=nope"},
        "wrong-secret",
        "stale",
    ],
)
async def test_bad_signature_rejected(client, db, pending, headers) -> None:
    payload = _event("checkout.session.completed", "cs_test_1")
    if headers == "wrong-secret":
        headers = _signed(payload, secret="whsec_other")
    elif headers == "stale":
        headers = _signed(payload, at=int(time.time()) - 3600)
    response = await _post(client, payload, headers)
    assert (response.status_code, response.json()) == (400, {"detail": "invalid_signature"})
    assert (await _state(db))[:4] == ("pending", "pending", None, "reserved")


async def test_missing_secret_rejects(client, db, pending, monkeypatch) -> None:
    monkeypatch.setattr(settings, "stripe_webhook_secret", "")
    payload = _event("checkout.session.completed", "cs_test_1")
    assert (await _post(client, payload)).status_code == 400


async def test_completed_activates_and_starts_72_hours(client, db, pending, fake_payments) -> None:
    payload = _event("checkout.session.completed", "cs_test_1", "pi_abc")
    response = await _post(client, payload)
    assert (response.status_code, response.json()) == (200, {"received": True})
    status, deposit, intent, deal_status, left = await _state(db)
    assert (status, deposit, intent, deal_status) == ("active", "held", "pi_abc", "reserved")
    assert left.total_seconds() > 71.9 * 3600
    assert fake_payments.called("payment_intent_status") == ["pi_abc"]
    seen = (await pending["alice"].get(f"/deals/{pending['deal']}")).json()["reservation"]
    assert seen["status"] == "active"

    # A duplicate delivery changes nothing and asks Stripe nothing.
    assert (await _post(client, payload)).status_code == 200
    assert (await _state(db))[:4] == ("active", "held", "pi_abc", "reserved")
    assert fake_payments.called("payment_intent_status") == ["pi_abc"]


async def test_completed_without_hold_stays_pending(client, db, pending, fake_payments) -> None:
    fake_payments.intent_status = "requires_payment_method"
    assert (await _post(client, _event("checkout.session.completed", "cs_test_1"))).status_code == 200
    assert (await _state(db))[:4] == ("pending", "pending", None, "reserved")


async def test_completed_provider_error_asks_stripe_to_retry(client, db, pending, fake_payments) -> None:
    fake_payments.fail.add("payment_intent_status")
    response = await _post(client, _event("checkout.session.completed", "cs_test_1"))
    assert response.status_code == 503
    assert (await _state(db))[:4] == ("pending", "pending", None, "reserved")


async def test_late_payment_for_abandoned_hold_is_voided(client, db, pending, fake_payments) -> None:
    assert (await pending["alice"].delete(f"/deals/{pending['deal']}/reservation")).status_code == 204
    assert (await _post(client, _event("checkout.session.completed", "cs_test_1", "pi_late"))).status_code == 200
    assert fake_payments.called("void") == ["pi_late"]
    assert (await _state(db))[:4] == ("abandoned", "released", "pi_late", "available")
    # Redelivery does not void twice.
    await _post(client, _event("checkout.session.completed", "cs_test_1", "pi_late"))
    assert fake_payments.called("void") == ["pi_late"]


async def test_late_payment_after_lapse_is_voided(client, db, pending, fake_payments) -> None:
    await db.execute(text("UPDATE reservations SET expires_at = now() - interval '1 second'"))
    await db.commit()
    assert (await _post(client, _event("checkout.session.completed", "cs_test_1", "pi_late"))).status_code == 200
    assert fake_payments.called("void") == ["pi_late"]
    assert (await _state(db))[:4] == ("abandoned", "released", "pi_late", "available")


async def test_late_payment_void_failure_is_retried_by_sweep(client, db, pending, fake_payments) -> None:
    assert (await pending["alice"].delete(f"/deals/{pending['deal']}/reservation")).status_code == 204
    fake_payments.fail.add("void")
    assert (await _post(client, _event("checkout.session.completed", "cs_test_1", "pi_late"))).status_code == 200
    assert (await _state(db))[:3] == ("abandoned", "held", "pi_late")
    fake_payments.fail.clear()
    await pending["op"].get("/deals")
    assert (await _state(db))[:2] == ("abandoned", "released")


async def test_expired_session_abandons_hold(client, db, pending) -> None:
    assert (await _post(client, _event("checkout.session.expired", "cs_test_1", None))).status_code == 200
    assert (await _state(db))[:4] == ("abandoned", "pending", None, "available")
    # A later expired event for a now-ended reservation is ignored.
    assert (await _post(client, _event("checkout.session.expired", "cs_test_1", None))).status_code == 200


async def test_unknown_session_and_event_type_ignored(client, db, pending, fake_payments) -> None:
    for payload in (
        _event("checkout.session.completed", "cs_unknown"),
        _event("payment_intent.created", "cs_test_1"),
        json.dumps({"type": "checkout.session.completed", "data": {}}).encode(),
    ):
        assert (await _post(client, payload)).status_code == 200
    assert (await _state(db))[:4] == ("pending", "pending", None, "reserved")
    assert fake_payments.called("payment_intent_status") == []
