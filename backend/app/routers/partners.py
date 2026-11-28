import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import require_roles
from app.models import PartnerProfile, Role, User
from app.schemas import (
    RADIUS_FIELDS,
    MyPartnerProfileOut,
    PartnerCriteria,
    PartnerCriteriaPatch,
    PartnerProfilePatch,
    PartnerRow,
    PartnerSlugPatch,
)

router = APIRouter(tags=["partners"])

partner_only = require_roles(Role.partner)
operator_only = require_roles(Role.operator)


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
    # The patch validator already requires the centre and radius fields to arrive together.
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    assert len({getattr(profile, name) is None for name in RADIUS_FIELDS}) == 1
    profile.updated_at = func.now()
    await db.commit()
    await db.refresh(profile)
    return _row(profile)
