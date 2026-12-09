import logging
import uuid

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy import Select, exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import require_roles
from app.email import send_email
from app.models import (
    AccessRequest,
    Deal,
    DealRecommendation,
    Invite,
    InvestorAttribution,
    PartnerProfile,
    Role,
    User,
)
from app.partners import resolve_attribution, slugify_name, unique_slug
from app.routers.auth import start_session
from app.schemas import (
    AcceptInvite,
    InviteCreate,
    InviteDealOut,
    InviteOut,
    InvitePreview,
    InviterOut,
    UserOut,
)
from app.security import INVITE_TTL, REF_COOKIE, hash_token, new_token, now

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


def invite_out(invite: Invite) -> InviteOut:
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


async def issue_invite(
    db: AsyncSession,
    inviter: User,
    email: str,
    role: Role,
    access_request_id: uuid.UUID | None = None,
    deal: Deal | None = None,
    note: str = "",
) -> Invite:
    """Create an invite in the caller's transaction and email it. The caller commits.

    With a deal (feature 10) the email names it and includes the partner's note.
    On an email failure the transaction is rolled back and 502 is raised.
    """
    if inviter.role == Role.partner and role != Role.investor:
        raise HTTPException(status_code=403, detail="forbidden")
    if await db.scalar(select(exists().where(User.email == email))):
        raise HTTPException(status_code=409, detail="user_exists")
    pending = exists().where(
        Invite.email == email, Invite.accepted_at.is_(None), Invite.expires_at > now()
    )
    if await db.scalar(select(pending)):
        raise HTTPException(status_code=409, detail="invite_pending")

    token = new_token()
    invite = Invite(
        email=email,
        role=role,
        token_hash=hash_token(token),
        invited_by_id=inviter.id,
        expires_at=now() + INVITE_TTL,
        access_request_id=access_request_id,
        deal_id=deal.id if deal is not None else None,
    )
    db.add(invite)
    await db.flush()

    link = f"{settings.frontend_base_url}/invite/{token}"
    accept = (
        f"Accept your invite here:\n\n{link}\n\n"
        "The invite is valid for 7 days and can be used once.\n"
    )
    if deal is None:
        subject = "You're invited to Deal Marketplace"
        body = f"{inviter.name} has invited you to join Deal Marketplace as {role.value}.\n\n" + accept
    else:
        subject = f"{inviter.name} has shared a deal with you on Deal Marketplace"
        body = deal_share_intro(inviter.name, deal.title, note) + accept
    try:
        await send_email(email, subject, body)
    except Exception:
        logger.exception("Failed to send invite email")
        await db.rollback()
        raise HTTPException(status_code=502, detail="email_failed")
    return invite


def deal_share_intro(sender_name: str, title: str, note: str) -> str:
    """The opening of a shared-deal email: who thinks the deal fits, then the note quoted line by line."""
    quoted = "".join(f"> {line}\n" for line in note.splitlines()) + "\n" if note else ""
    return f'{sender_name} thinks you\'ll be interested in "{title}" on Deal Marketplace.\n\n' + quoted


@router.post("", status_code=201, response_model=InviteOut)
async def create_invite(
    payload: InviteCreate,
    inviter: User = Depends(require_roles(Role.operator, Role.partner)),
    db: AsyncSession = Depends(get_session),
) -> InviteOut:
    invite = await issue_invite(db, inviter, payload.email, Role(payload.role))
    await db.commit()
    await db.refresh(invite, ["invited_by"])
    return invite_out(invite)


@router.get("", response_model=list[InviteOut])
async def list_invites(
    user: User = Depends(require_roles(Role.operator, Role.partner)),
    db: AsyncSession = Depends(get_session),
) -> list[InviteOut]:
    query = select(Invite).order_by(Invite.created_at.desc())
    if user.role == Role.partner:
        query = query.where(Invite.invited_by_id == user.id)
    invites = await db.scalars(query)
    return [invite_out(invite) for invite in invites]


@router.get("/{token}", response_model=InvitePreview)
async def preview_invite(token: str, db: AsyncSession = Depends(get_session)) -> InvitePreview:
    invite = await db.scalar(_pending_by_hash(token))
    if invite is None:
        raise _invalid()
    deal = await db.get(Deal, invite.deal_id) if invite.deal_id is not None else None
    return InvitePreview(
        email=invite.email,
        role=invite.role,
        invited_by_name=invite.invited_by.name,
        deal=InviteDealOut(id=deal.id, title=deal.title) if deal is not None else None,
    )


@router.post("/{token}/accept", status_code=201, response_model=UserOut)
async def accept_invite(
    token: str,
    payload: AcceptInvite,
    response: Response,
    db: AsyncSession = Depends(get_session),
    ref_partner: str | None = Cookie(default=None, alias=REF_COOKIE),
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
    if user.role == Role.partner:
        slug = await unique_slug(db, slugify_name(user.name))
        db.add(PartnerProfile(user_id=user.id, slug=slug, display_name=user.name))
    attribution = resolve_attribution(
        user.role,
        await _request_partner_id(db, invite),
        invite.invited_by_id,
        invite.invited_by.role,
        await _cookie_partner_id(db, ref_partner),
        shared_deal=invite.deal_id is not None,
    )
    if attribution is not None:
        partner_id, source = attribution
        db.add(InvestorAttribution(investor_id=user.id, partner_id=partner_id, source=source))
    if invite.deal_id is not None and user.role == Role.investor:
        # The shared deal now shows in the new investor's Recommended section (feature 10).
        await db.execute(
            update(DealRecommendation)
            .where(DealRecommendation.invite_id == invite.id)
            .values(investor_id=user.id)
        )
    start_session(db, response, user.id)
    await db.commit()
    response.delete_cookie(REF_COOKIE, path="/", httponly=True, samesite="lax", secure=settings.cookie_secure)
    return user


async def _request_partner_id(db: AsyncSession, invite: Invite) -> uuid.UUID | None:
    if invite.access_request_id is None:
        return None
    return await db.scalar(
        select(AccessRequest.partner_id).where(AccessRequest.id == invite.access_request_id)
    )


async def _cookie_partner_id(db: AsyncSession, raw: str | None) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        partner_id = uuid.UUID(raw)
    except ValueError:
        return None
    is_partner = exists().where(User.id == partner_id, User.role == Role.partner)
    return partner_id if await db.scalar(select(is_partner)) else None
