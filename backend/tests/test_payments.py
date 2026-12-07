"""app.payments outcome handling against a fake Stripe client (F-22, F-23). No network calls."""

from types import SimpleNamespace

import pytest
import stripe

from app import payments
from app.payments import DepositCaptured, PaymentError, PaymentUnavailable


class FakeIntents:
    def __init__(self, status: str, error: stripe.StripeError | None = None) -> None:
        self.status = status
        self.error = error
        self.calls: list[str] = []

    async def _call(self, name: str, intent: str):
        self.calls.append(name)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(id=intent, status=self.status)

    async def capture_async(self, intent: str):
        return await self._call("capture", intent)

    async def cancel_async(self, intent: str):
        return await self._call("cancel", intent)

    async def retrieve_async(self, intent: str):
        self.calls.append("retrieve")
        return SimpleNamespace(id=intent, status=self.status)


def _use(monkeypatch: pytest.MonkeyPatch, intents: FakeIntents) -> FakeIntents:
    client = SimpleNamespace(v1=SimpleNamespace(payment_intents=intents))
    monkeypatch.setattr(payments, "_client", lambda: client)
    return intents


async def test_capture_succeeds_plainly(monkeypatch) -> None:
    intents = _use(monkeypatch, FakeIntents("succeeded"))
    await payments.capture("pi_1")
    assert intents.calls == ["capture"]


@pytest.mark.parametrize("error", [stripe.APIConnectionError("timed out"), stripe.InvalidRequestError("already captured", None)])
async def test_capture_already_succeeded_counts_as_captured(monkeypatch, error) -> None:
    intents = _use(monkeypatch, FakeIntents("succeeded", error))
    await payments.capture("pi_1")
    assert intents.calls == ["capture", "retrieve"]


async def test_capture_failure_with_hold_still_open_raises(monkeypatch) -> None:
    _use(monkeypatch, FakeIntents("requires_capture", stripe.InvalidRequestError("nope", None)))
    with pytest.raises(PaymentError) as caught:
        await payments.capture("pi_1")
    assert not isinstance(caught.value, PaymentUnavailable)


async def test_capture_timeout_with_hold_still_open_is_unavailable(monkeypatch) -> None:
    _use(monkeypatch, FakeIntents("requires_capture", stripe.APIConnectionError("timed out")))
    with pytest.raises(PaymentUnavailable):
        await payments.capture("pi_1")


async def test_void_outcomes(monkeypatch) -> None:
    _use(monkeypatch, FakeIntents("canceled", stripe.InvalidRequestError("already canceled", None)))
    await payments.void("pi_1")  # Already released.

    _use(monkeypatch, FakeIntents("succeeded", stripe.InvalidRequestError("cannot cancel", None)))
    with pytest.raises(DepositCaptured):
        await payments.void("pi_1")

    intents = _use(monkeypatch, FakeIntents("requires_capture", stripe.APIConnectionError("timed out")))
    with pytest.raises(PaymentUnavailable):
        await payments.void("pi_1")
    assert intents.calls == ["cancel"]  # No status check when Stripe is unreachable.

    _use(monkeypatch, FakeIntents("requires_capture", stripe.InvalidRequestError("resource_missing", None)))
    with pytest.raises(PaymentError) as caught:
        await payments.void("pi_1")
    assert type(caught.value) is PaymentError
