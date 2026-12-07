import uuid

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Response
from sqlalchemy import exists, select, text
from sqlalchemy.dialects.postgresql import Insert, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import get_optional_user
from app.models import AccessRequest, InviteChannel, LandingVisit, PartnerProfile, User
from app.schemas import AccessRequestIn, LandingOut
from app.security import REF_COOKIE, REF_COOKIE_TTL

router = APIRouter(prefix="/landing", tags=["landing"])

REQUEST_RECEIVED = "Thanks, we've passed your details on."


async def _profile_or_404(db: AsyncSession, slug: str) -> PartnerProfile:
    profile = await db.scalar(select(PartnerProfile).where(PartnerProfile.slug == slug))
    if profile is None:
        raise HTTPException(status_code=404, detail="partner_not_found")
    return profile


TRACKED_VIAS = {InviteChannel.link.value, InviteChannel.qr.value, InviteChannel.share.value}


def channel_from_via(value: str | None) -> InviteChannel:
    """The channel a public link was tagged with. Never raises: a mistyped `via` still loads."""
    return InviteChannel(value) if value in TRACKED_VIAS else InviteChannel.direct


def access_request_insert(partner_id: uuid.UUID, payload: AccessRequestIn) -> Insert:
    """Insert a pending request, skipping a duplicate pending one for the same partner and email.

    The conflict target's predicate must be literal SQL. A bound `status` parameter stops
    matching the partial unique index once Postgres switches to a generic plan (F-10).
    """
    return (
        insert(AccessRequest)
        .values(
            partner_id=partner_id,
            name=payload.name,
            email=payload.email,
            phone=payload.phone,
            channel=payload.channel,
        )
        .on_conflict_do_nothing(
            index_elements=["partner_id", "email"],
            index_where=text("status = 'pending'"),
        )
    )


@router.get("/{slug}", response_model=LandingOut)
async def landing(
    slug: str,
    response: Response,
    user: User | None = Depends(get_optional_user),
    ref_partner: str | None = Cookie(default=None, alias=REF_COOKIE),
    via: str | None = Query(default=None),
    db: AsyncSession = Depends(get_session),
) -> PartnerProfile:
    profile = await _profile_or_404(db, slug)
    # First touch wins: only anonymous visitors without an existing referral get the cookie.
    # The same rule decides what counts as a visit, so each browser counts once (feature 9).
    if user is None and not ref_partner:
        db.add(LandingVisit(partner_id=profile.user_id, channel=channel_from_via(via)))
        await db.commit()
        response.set_cookie(
            REF_COOKIE,
            str(profile.user_id),
            max_age=int(REF_COOKIE_TTL.total_seconds()),
            httponly=True,
            samesite="lax",
            secure=settings.cookie_secure,
            path="/",
        )
    return profile


@router.post("/{slug}/access-requests", status_code=202)
async def request_access(
    slug: str,
    payload: AccessRequestIn,
    db: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    profile = await _profile_or_404(db, slug)
    # The response is identical whether or not a row is created, so the form
    # never reveals which emails already have accounts or pending requests.
    if not await db.scalar(select(exists().where(User.email == payload.email))):
        await db.execute(access_request_insert(profile.user_id, payload))
        await db.commit()
    return {"detail": REQUEST_RECEIVED}
