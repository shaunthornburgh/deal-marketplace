import logging

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import Select, exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import require_roles
from app.email import send_email
from app.models import Invite, Role, User
from app.routers.auth import start_session
from app.schemas import AcceptInvite, InviteCreate, InviteOut, InvitePreview, InviterOut, UserOut
from app.security import INVITE_TTL, hash_token, new_token, now

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/invites", tags=["invites"])


def _invalid() -> HTTPException:
    return HTTPException(status_code=404, detail="invalid_or_expired")


def _status(invite: Invite) -> str:
    if invite.accepted_at is not None:
        return "accepted"
    if invite.expires_at <= now():
        return "expired"
    return "pending"


def _invite_out(invite: Invite) -> InviteOut:
    return InviteOut(
        id=invite.id,
        email=invite.email,
        role=invite.role,
        status=_status(invite),
        created_at=invite.created_at,
        expires_at=invite.expires_at,
        invited_by=InviterOut.model_validate(invite.invited_by),
    )


def _pending_by_hash(token: str) -> Select[tuple[Invite]]:
    return select(Invite).where(
        Invite.token_hash == hash_token(token),
        Invite.accepted_at.is_(None),
        Invite.expires_at > now(),
    )


@router.post("", status_code=201, response_model=InviteOut)
async def create_invite(
    payload: InviteCreate,
    inviter: User = Depends(require_roles(Role.operator, Role.partner)),
    db: AsyncSession = Depends(get_session),
) -> InviteOut:
    if inviter.role == Role.partner and payload.role != Role.investor.value:
        raise HTTPException(status_code=403, detail="forbidden")
    if await db.scalar(select(exists().where(User.email == payload.email))):
        raise HTTPException(status_code=409, detail="user_exists")
    pending = exists().where(
        Invite.email == payload.email, Invite.accepted_at.is_(None), Invite.expires_at > now()
    )
    if await db.scalar(select(pending)):
        raise HTTPException(status_code=409, detail="invite_pending")

    token = new_token()
    invite = Invite(
        email=payload.email,
        role=Role(payload.role),
        token_hash=hash_token(token),
        invited_by_id=inviter.id,
        expires_at=now() + INVITE_TTL,
    )
    db.add(invite)
    await db.flush()

    link = f"{settings.frontend_base_url}/invite/{token}"
    body = (
        f"{inviter.name} has invited you to join Deal Marketplace as {payload.role}.\n\n"
        f"Accept your invite here:\n\n{link}\n\n"
        "The invite is valid for 7 days and can be used once.\n"
    )
    try:
        await send_email(payload.email, "You're invited to Deal Marketplace", body)
    except Exception:
        logger.exception("Failed to send invite email")
        await db.rollback()
        raise HTTPException(status_code=502, detail="email_failed")

    await db.commit()
    await db.refresh(invite, ["invited_by"])
    return _invite_out(invite)


@router.get("", response_model=list[InviteOut])
async def list_invites(
    user: User = Depends(require_roles(Role.operator, Role.partner)),
    db: AsyncSession = Depends(get_session),
) -> list[InviteOut]:
    query = select(Invite).order_by(Invite.created_at.desc())
    if user.role == Role.partner:
        query = query.where(Invite.invited_by_id == user.id)
    invites = await db.scalars(query)
    return [_invite_out(invite) for invite in invites]


@router.get("/{token}", response_model=InvitePreview)
async def preview_invite(token: str, db: AsyncSession = Depends(get_session)) -> InvitePreview:
    invite = await db.scalar(_pending_by_hash(token))
    if invite is None:
        raise _invalid()
    return InvitePreview(email=invite.email, role=invite.role, invited_by_name=invite.invited_by.name)


@router.post("/{token}/accept", status_code=201, response_model=UserOut)
async def accept_invite(
    token: str,
    payload: AcceptInvite,
    response: Response,
    db: AsyncSession = Depends(get_session),
) -> User:
    invite = await db.scalar(_pending_by_hash(token).with_for_update(of=Invite))
    if invite is None:
        raise _invalid()
    if await db.scalar(select(exists().where(User.email == invite.email))):
        raise HTTPException(status_code=409, detail="user_exists")

    user = User(
        email=invite.email, name=payload.name, role=invite.role, invited_by_id=invite.invited_by_id
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="user_exists")
    await db.execute(
        update(Invite)
        .where(Invite.id == invite.id)
        .values(accepted_at=now(), accepted_user_id=user.id)
    )
    start_session(db, response, user.id)
    await db.commit()
    return user
