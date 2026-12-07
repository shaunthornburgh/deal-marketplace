"""The one Stripe seam: every Stripe call goes through here, so tests patch a single module."""

import json
import logging
import uuid
from datetime import datetime
from typing import Any

import stripe

from app.config import settings

logger = logging.getLogger(__name__)

DEPOSIT_PENCE = 100_000
CURRENCY = "gbp"


class PaymentError(Exception):
    """Any failure talking to Stripe."""


class PaymentUnavailable(PaymentError):
    """Stripe could not be reached (connection error or timeout); the outcome is unknown."""


class DepositCaptured(PaymentError):
    """A void found the hold already captured: the investor was charged and needs a refund."""


def _payment_error(err: stripe.StripeError) -> PaymentError:
    if isinstance(err, stripe.APIConnectionError):
        return PaymentUnavailable(str(err))
    return PaymentError(str(err))


class InvalidWebhook(Exception):
    """A webhook whose signature or payload does not verify."""


def payments_configured() -> bool:
    return bool(settings.stripe_secret_key)


# Stripe calls sit on request paths, so fail fast instead of the SDK's 80-second default.
TIMEOUT_SECONDS = 10


def _client() -> stripe.StripeClient:
    return stripe.StripeClient(
        settings.stripe_secret_key,
        http_client=stripe.HTTPXClient(timeout=TIMEOUT_SECONDS),
        max_network_retries=0,
    )


def deal_url(deal_id: uuid.UUID) -> str:
    return f"{settings.frontend_base_url}/deals/{deal_id}"


async def create_checkout(
    reservation_id: uuid.UUID, deal_id: uuid.UUID, deal_title: str, expires_at: datetime
) -> tuple[str, str]:
    """Open a Checkout Session for the deposit card hold; return (session id, hosted URL)."""
    return_url = deal_url(deal_id)
    metadata = {"reservation_id": str(reservation_id)}
    try:
        session = await _client().v1.checkout.sessions.create_async(
            params={
                "mode": "payment",
                "line_items": [
                    {
                        "quantity": 1,
                        "price_data": {
                            "currency": CURRENCY,
                            "unit_amount": DEPOSIT_PENCE,
                            "product_data": {"name": f"Reservation deposit: {deal_title}"},
                        },
                    }
                ],
                "payment_intent_data": {"capture_method": "manual", "metadata": metadata},
                "metadata": metadata,
                "client_reference_id": str(reservation_id),
                "expires_at": int(expires_at.timestamp()),
                "success_url": f"{return_url}?reserve=success",
                "cancel_url": f"{return_url}?reserve=cancelled",
            }
        )
    except stripe.StripeError as err:
        raise PaymentError(str(err)) from err
    if session.url is None:
        raise PaymentError("checkout session has no url")
    return session.id, session.url


async def checkout_url(session_id: str, deal_id: uuid.UUID) -> str | None:
    """Where to send a resuming investor: the hosted page while the session is open, the deal's
    success page once it is paid (the webhook may still be on its way), or None once it expired."""
    try:
        session = await _client().v1.checkout.sessions.retrieve_async(session_id)
    except stripe.StripeError as err:
        raise PaymentError(str(err)) from err
    if session.status == "open":
        return session.url
    if session.status == "complete":
        return f"{deal_url(deal_id)}?reserve=success"
    return None


async def expire_checkout(session_id: str) -> None:
    """Close an open session so it can no longer be paid. Best effort: failures are logged."""
    try:
        await _client().v1.checkout.sessions.expire_async(session_id)
    except stripe.StripeError as err:
        logger.warning("Could not expire checkout session %s: %s", session_id, err)


async def payment_intent_status(payment_intent_id: str) -> str:
    try:
        intent = await _client().v1.payment_intents.retrieve_async(payment_intent_id)
    except stripe.StripeError as err:
        raise _payment_error(err) from err
    return intent.status


async def void(payment_intent_id: str) -> None:
    """Release an uncaptured card hold. A hold that is already cancelled counts as released;
    one already captured raises DepositCaptured, since no void can ever succeed for it."""
    try:
        await _client().v1.payment_intents.cancel_async(payment_intent_id)
    except stripe.StripeError as err:
        if isinstance(err, stripe.APIConnectionError):
            raise PaymentUnavailable(str(err)) from err
        status = await payment_intent_status(payment_intent_id)
        if status == "canceled":
            return
        if status == "succeeded":
            raise DepositCaptured(payment_intent_id) from err
        raise PaymentError(str(err)) from err


async def capture(payment_intent_id: str) -> None:
    """Charge the held deposit. Safe to retry: a capture that already went through (for example
    one whose response timed out) counts as success (F-22)."""
    try:
        await _client().v1.payment_intents.capture_async(payment_intent_id)
    except stripe.StripeError as err:
        try:
            status = await payment_intent_status(payment_intent_id)
        except PaymentError:
            raise _payment_error(err) from err
        if status == "succeeded":
            return
        raise _payment_error(err) from err


def verify_event(payload: bytes, signature: str | None) -> dict[str, Any]:
    """Check Stripe's signature header and return the parsed event."""
    if not settings.stripe_webhook_secret or not signature:
        raise InvalidWebhook
    try:
        stripe.WebhookSignature.verify_header(
            payload.decode("utf-8"), signature, settings.stripe_webhook_secret, 300
        )
        event = json.loads(payload)
    except (stripe.SignatureVerificationError, UnicodeDecodeError, ValueError) as err:
        raise InvalidWebhook from err
    if not isinstance(event, dict):
        raise InvalidWebhook
    return event
