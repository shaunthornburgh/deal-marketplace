from collections.abc import Awaitable, Callable

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Role, Session, User
from app.security import SESSION_COOKIE, hash_token, now


async def get_current_user(
    db: AsyncSession = Depends(get_session),
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
) -> User:
    if not session_token:
        raise HTTPException(status_code=401, detail="not_authenticated")
    session = await db.scalar(
        select(Session).where(
            Session.token_hash == hash_token(session_token), Session.expires_at > now()
        )
    )
    if session is None:
        raise HTTPException(status_code=401, detail="not_authenticated")
    return session.user


def require_roles(*roles: Role) -> Callable[..., Awaitable[User]]:
    async def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="forbidden")
        return user

    return dependency
