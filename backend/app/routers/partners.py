import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.invite_tools import invite_activity, invite_url, landing_url, qr_png, qr_svg
from app.models import InviteChannel, InvestorAttribution, InvestorRequirements, PartnerProfile, Role, User
from app.schemas import (
    InviteActivityOut,
    InviteLinkOut,
    InvestorRequirementsPatch,
    LinkedInvestorOut,
    MyRequirementsOut,
    MyPartnerProfileOut,
    PartnerCriteria,
    PartnerCriteriaPatch,
    PartnerProfilePatch,
    PartnerRow,
    PartnerSlugPatch,
    patch_values,
)
from app.schemas import InvestorRequirements as InvestorRequirementsOut

router = APIRouter(tags=["partners"])

partner_only = require_roles(Role.partner)
operator_only = require_roles(Role.operator)
investor_only = require_roles(Role.investor)


def _row(profile: PartnerProfile) -> PartnerRow:
    return PartnerRow(
        user_id=profile.user_id,
        email=profile.user.email,
        display_name=profile.display_name,
        slug=profile.slug,
        created_at=profile.created_at,
        criteria=PartnerCriteria.model_validate(profile),
    )


def _my_profile(profile: PartnerProfile) -> MyPartnerProfileOut:
    return MyPartnerProfileOut(
        slug=profile.slug,
        display_name=profile.display_name,
        bio=profile.bio,
        criteria=PartnerCriteria.model_validate(profile),
    )


async def _own_profile(db: AsyncSession, partner: User) -> PartnerProfile:
    profile = await db.get(PartnerProfile, partner.id)
    if profile is None:
        # Every partner gets a profile at invite acceptance or in migration 0003.
        raise HTTPException(status_code=404, detail="profile_not_found")
    return profile


@router.get("/me/partner-profile", response_model=MyPartnerProfileOut)
async def get_my_profile(
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> MyPartnerProfileOut:
    return _my_profile(await _own_profile(db, partner))


@router.patch("/me/partner-profile", response_model=MyPartnerProfileOut)
async def update_my_profile(
    payload: PartnerProfilePatch,
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> MyPartnerProfileOut:
    profile = await _own_profile(db, partner)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    profile.updated_at = func.now()
    await db.commit()
    await db.refresh(profile)
    return _my_profile(profile)


@router.get("/partners", response_model=list[PartnerRow])
async def list_partners(
    _: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> list[PartnerRow]:
    profiles = await db.scalars(select(PartnerProfile).order_by(func.lower(PartnerProfile.display_name)))
    return [_row(profile) for profile in profiles]


@router.patch("/partners/{user_id}", response_model=PartnerRow)
async def update_partner_slug(
    user_id: uuid.UUID,
    payload: PartnerSlugPatch,
    _: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> PartnerRow:
    profile = await db.get(PartnerProfile, user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="partner_not_found")
    if payload.slug != profile.slug:
        taken = exists().where(PartnerProfile.slug == payload.slug)
        if await db.scalar(select(taken)):
            raise HTTPException(status_code=409, detail="slug_taken")
        profile.slug = payload.slug
        profile.updated_at = func.now()
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(status_code=409, detail="slug_taken")
        await db.refresh(profile)
    return _row(profile)


@router.patch("/partners/{user_id}/criteria", response_model=PartnerRow)
async def update_partner_criteria(
    user_id: uuid.UUID,
    payload: PartnerCriteriaPatch,
    _: User = Depends(operator_only),
    db: AsyncSession = Depends(get_session),
) -> PartnerRow:
    profile = await db.get(PartnerProfile, user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="partner_not_found")
    for field, value in patch_values(payload).items():
        setattr(profile, field, value)
    profile.updated_at = func.now()
    await db.commit()
    await db.refresh(profile)
    return _row(profile)


def _requirements(row: InvestorRequirements | None) -> InvestorRequirementsOut:
    return InvestorRequirementsOut.model_validate(row) if row is not None else InvestorRequirementsOut()


def _linked_investors(partner_id: uuid.UUID):
    """Investors attributed to the partner, with their requirements row when one exists."""
    return (
        select(User, InvestorAttribution.created_at, InvestorRequirements)
        .join(InvestorAttribution, InvestorAttribution.investor_id == User.id)
        .outerjoin(InvestorRequirements, InvestorRequirements.investor_id == User.id)
        .where(InvestorAttribution.partner_id == partner_id)
    )


def _linked_out(investor: User, linked_at: datetime, row: InvestorRequirements | None) -> LinkedInvestorOut:
    return LinkedInvestorOut(
        user_id=investor.id,
        name=investor.name,
        email=investor.email,
        linked_at=linked_at,
        requirements=_requirements(row),
    )


@router.get("/me/investors", response_model=list[LinkedInvestorOut])
async def list_my_investors(
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> list[LinkedInvestorOut]:
    rows = await db.execute(_linked_investors(partner.id).order_by(func.lower(User.name), User.id))
    return [_linked_out(*row) for row in rows]


@router.patch("/me/investors/{investor_id}/requirements", response_model=LinkedInvestorOut)
async def update_investor_requirements(
    investor_id: uuid.UUID,
    payload: InvestorRequirementsPatch,
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> LinkedInvestorOut:
    partner_id = partner.id  # read before commit expires the session's objects
    # Ownership comes from the attribution, never the client. Unknown ids and other
    # partners' investors get the same 404 so neither is revealed.
    linked = await db.scalar(
        select(InvestorAttribution.investor_id).where(
            InvestorAttribution.investor_id == investor_id,
            InvestorAttribution.partner_id == partner_id,
        )
    )
    if linked is None:
        raise HTTPException(status_code=404, detail="investor_not_found")
    # Atomic first save: concurrent PATCHes cannot both insert.
    await db.execute(insert(InvestorRequirements).values(investor_id=investor_id).on_conflict_do_nothing())
    row = await db.get(InvestorRequirements, investor_id, with_for_update=True)
    assert row is not None
    for field, value in patch_values(payload).items():
        setattr(row, field, value)
    row.updated_at = func.now()
    await db.commit()
    investor, linked_at, saved = (
        await db.execute(_linked_investors(partner_id).where(User.id == investor_id))
    ).one()
    return _linked_out(investor, linked_at, saved)


@router.get("/me/requirements", response_model=MyRequirementsOut)
async def get_my_requirements(
    investor: User = Depends(investor_only),
    db: AsyncSession = Depends(get_session),
) -> MyRequirementsOut:
    found = (
        await db.execute(
            select(PartnerProfile.display_name, InvestorRequirements)
            .select_from(InvestorAttribution)
            .join(PartnerProfile, PartnerProfile.user_id == InvestorAttribution.partner_id)
            .outerjoin(InvestorRequirements, InvestorRequirements.investor_id == InvestorAttribution.investor_id)
            .where(InvestorAttribution.investor_id == investor.id)
        )
    ).one_or_none()
    if found is None:
        # Operator-invited investors have no partner (a partner without a profile is treated the same).
        raise HTTPException(status_code=404, detail="no_partner")
    display_name, row = found
    return MyRequirementsOut(partner_display_name=display_name, requirements=_requirements(row))


async def _own_profile(db: AsyncSession, partner: User) -> PartnerProfile:
    profile = await db.get(PartnerProfile, partner.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="no_profile")
    return profile


@router.get("/me/invite-link", response_model=InviteLinkOut)
async def my_invite_link(
    partner: User = Depends(partner_only), db: AsyncSession = Depends(get_session)
) -> InviteLinkOut:
    return InviteLinkOut(url=landing_url((await _own_profile(db, partner)).slug))


@router.get("/me/invite-qr.svg", response_class=Response)
async def my_invite_qr_svg(
    partner: User = Depends(partner_only), db: AsyncSession = Depends(get_session)
) -> Response:
    profile = await _own_profile(db, partner)
    return Response(
        qr_svg(invite_url(profile.slug, InviteChannel.qr)),
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.get("/me/invite-qr.png", response_class=Response)
async def my_invite_qr_png(
    partner: User = Depends(partner_only), db: AsyncSession = Depends(get_session)
) -> Response:
    profile = await _own_profile(db, partner)
    return Response(
        qr_png(invite_url(profile.slug, InviteChannel.qr)),
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="invite-qr-{profile.slug}.png"'},
    )


@router.get("/me/invite-activity", response_model=InviteActivityOut)
async def my_invite_activity(
    partner: User = Depends(partner_only), db: AsyncSession = Depends(get_session)
) -> InviteActivityOut:
    await _own_profile(db, partner)
    now = await db.scalar(select(func.now()))
    assert now is not None
    return InviteActivityOut.model_validate({"channels": await invite_activity(db, partner.id, now)})
