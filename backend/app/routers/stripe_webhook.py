from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app import payments
from app.db import get_session
from app.payments import InvalidWebhook, PaymentError
from app.reservations import checkout_completed, checkout_expired

router = APIRouter(prefix="/stripe", tags=["stripe"])

RECEIVED = {"received": True}


@router.post("/webhook")
async def stripe_webhook(request: Request, db: AsyncSession = Depends(get_session)) -> JSONResponse:
    """Stripe's signature is the only trust boundary here; the session id it carries is looked up
    in our own reservations, and metadata is never trusted on its own."""
    try:
        event = payments.verify_event(await request.body(), request.headers.get("stripe-signature"))
    except InvalidWebhook:
        return JSONResponse({"detail": "invalid_signature"}, status_code=400)

    obj: Any = (event.get("data") or {}).get("object") or {}
    session_id = obj.get("id") if isinstance(obj, dict) else None
    if not isinstance(session_id, str):
        return JSONResponse(RECEIVED)
    try:
        if event.get("type") == "checkout.session.completed":
            payment_intent = obj.get("payment_intent")
            if isinstance(payment_intent, str):
                await checkout_completed(db, session_id, payment_intent)
        elif event.get("type") == "checkout.session.expired":
            await checkout_expired(db, session_id)
    except PaymentError:
        # Stripe retries failed deliveries, so the activation is attempted again later.
        return JSONResponse({"detail": "payment_provider_error"}, status_code=503)
    return JSONResponse(RECEIVED)
