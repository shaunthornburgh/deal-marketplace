import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import get_current_user
from app.email import send_email
from app.models import LoginToken, Session, User
from app.schemas import MagicLinkRequest, UserOut, VerifyRequest
from app.security import (
    LOGIN_TOKEN_TTL,
    SESSION_COOKIE,
    SESSION_TTL,
    hash_token,
    new_token,
    now,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

MAGIC_LINK_DETAIL = "If that email has an account, a sign-in link is on its way."


def start_session(db: AsyncSession, response: Response, user_id: uuid.UUID) -> None:
    """Add a session row to the caller's transaction and set the cookie."""
    token = new_token()
    db.add(Session(user_id=user_id, token_hash=hash_token(token), expires_at=now() + SESSION_TTL))
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


async def _send_magic_link(email: str, token: str) -> None:
    link = f"{settings.frontend_base_url}/auth/verify?token={token}"
    body = (
        "Use this link to sign in to Deal Marketplace:\n\n"
        f"{link}\n\n"
        "The link expires in 15 minutes and can be used once. "
        "If you didn't ask for it, you can ignore this email.\n"
    )
    try:
        await send_email(email, "Your Deal Marketplace sign-in link", body)
    except Exception:
        logger.exception("Failed to send sign-in email")


@router.post("/magic-link", status_code=202)
async def request_magic_link(
    payload: MagicLinkRequest,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    user = await db.scalar(select(User).where(User.email == payload.email))
    if user is not None:
        token = new_token()
        db.add(
            LoginToken(
                user_id=user.id, token_hash=hash_token(token), expires_at=now() + LOGIN_TOKEN_TTL
            )
        )
        await db.commit()
        background.add_task(_send_magic_link, user.email, token)
    return {"detail": MAGIC_LINK_DETAIL}


@router.post("/verify", response_model=UserOut)
async def verify(
    payload: VerifyRequest, response: Response, db: AsyncSession = Depends(get_session)
) -> User:
    user_id = await db.scalar(
        update(LoginToken)
        .where(
            LoginToken.token_hash == hash_token(payload.token),
            LoginToken.used_at.is_(None),
            LoginToken.expires_at > now(),
        )
        .values(used_at=now())
        .returning(LoginToken.user_id)
    )
    if user_id is None:
        raise HTTPException(status_code=400, detail="invalid_or_expired")
    start_session(db, response, user_id)
    await db.commit()
    user = await db.get(User, user_id)
    assert user is not None
    return user


@router.post("/logout", status_code=204)
async def logout(
    response: Response,
    db: AsyncSession = Depends(get_session),
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
) -> None:
    if session_token:
        await db.execute(delete(Session).where(Session.token_hash == hash_token(session_token)))
        await db.commit()
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=settings.cookie_secure
    )


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> User:
    return user
