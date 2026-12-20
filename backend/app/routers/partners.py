import logging
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import exists, func, select
from sqlalchemy.orm import aliased
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import require_roles
from app.email import send_email
from app.invite_tools import invite_activity, invite_url, landing_url, qr_png, qr_svg
from app.models import (
    Deal,
    DealRecommendation,
    DealStatus,
    InviteChannel,
    InvestorAttribution,
    InvestorRequirements,
    PartnerProfile,
    RecommendationKind,
    Reservation,
    ReservationStatus,
    Role,
    User,
)
from app.routers.deals import get_visible_deal_or_404
from app.routers.invites import deal_share_intro, issue_invite
from app.deals import PERMITTED_DEVELOPMENT
from app.visibility import deal_visible, investor_criteria
from app.schemas import (
    DashboardBuyerOut,
    DashboardBuyersOut,
    DashboardDealOut,
    DashboardDealsOut,
    DashboardOut,
    DashboardRecommendationOut,
    DashboardRecommendationsOut,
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
    RecommendationOut,
    RecommendIn,
    RecommendTargetOut,
    RecommendTargetsOut,
    SendDealIn,
    SendDealOut,
    patch_values,
)
from app.schemas import InvestorRequirements as InvestorRequirementsOut

router = APIRouter(tags=["partners"])
logger = logging.getLogger(__name__)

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
        raise HTTPException(status_code=404, detail="no_profile")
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
    values = patch_values(payload)
    for field, value in values.items():
        setattr(profile, field, value)
    await _merge_pd_subtypes(db, profile, values)
    profile.updated_at = func.now()
    await db.commit()
    await db.refresh(profile)
    return _row(profile)


async def _merge_pd_subtypes(
    db: AsyncSession, row: PartnerProfile | InvestorRequirements, values: dict
) -> None:
    """PD subtypes narrow Permitted Development only: they need PD, and dropping PD drops them (feature 14)."""
    if PERMITTED_DEVELOPMENT in row.property_type_tags:
        return
    if values.get("pd_subtypes"):
        await db.rollback()
        raise HTTPException(
            status_code=422,
            detail=[{
                "loc": ["body", "pd_subtypes"],
                "msg": "PD subtypes need the Permitted Development property type",
                "type": "value_error",
            }],
        )
    row.pd_subtypes = []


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
    values = patch_values(payload)
    for field, value in values.items():
        setattr(row, field, value)
    await _merge_pd_subtypes(db, row, values)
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


# Feature 10: partner recommend / send deal.


async def _shareable_deal(db: AsyncSession, partner: User, deal_id: uuid.UUID):
    """A deal the partner can see that isn't sold. Deals outside their criteria look missing."""
    deal = await get_visible_deal_or_404(db, deal_id, partner)
    if deal.status == DealStatus.sold:
        raise HTTPException(status_code=409, detail="deal_sold")
    return deal


@router.get("/me/deals/{deal_id}/recommendations", response_model=RecommendTargetsOut)
async def list_recommend_targets(
    deal_id: uuid.UUID,
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> RecommendTargetsOut:
    profile = await _own_profile(db, partner)
    deal = await _shareable_deal(db, partner, deal_id)
    rows = (await db.execute(_linked_investors(partner.id).order_by(func.lower(User.name), User.id))).all()
    recommended = dict(
        (
            await db.execute(
                select(DealRecommendation.investor_id, DealRecommendation.created_at).where(
                    DealRecommendation.deal_id == deal.id,
                    DealRecommendation.investor_id.in_([investor.id for investor, _, _ in rows]),
                )
            )
        ).all()
    )
    return RecommendTargetsOut(
        investors=[
            RecommendTargetOut(
                id=investor.id,
                name=investor.name,
                email=investor.email,
                eligible=deal_visible(investor_criteria(profile, requirements), deal),
                recommended_at=recommended.get(investor.id),
            )
            for investor, _, requirements in rows
        ]
    )


@router.post("/me/deals/{deal_id}/recommendations", status_code=201, response_model=RecommendationOut)
async def recommend_deal(
    deal_id: uuid.UUID,
    payload: RecommendIn,
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> RecommendationOut:
    partner_id = partner.id  # read before commit expires the session's objects
    profile = await _own_profile(db, partner)
    deal = await _shareable_deal(db, partner, deal_id)
    # Ownership comes from the attribution, never the client: another partner's investor looks missing.
    found = (
        await db.execute(_linked_investors(partner_id).where(User.id == payload.investor_id))
    ).one_or_none()
    if found is None:
        raise HTTPException(status_code=404, detail="investor_not_found")
    investor, _, requirements = found
    if not deal_visible(investor_criteria(profile, requirements), deal):
        raise HTTPException(status_code=409, detail="not_eligible")
    row = DealRecommendation(
        partner_id=partner_id,
        deal_id=deal.id,
        kind=RecommendationKind.recommend,
        investor_id=payload.investor_id,
        note=payload.note,
    )
    db.add(row)
    try:
        # Flush before emailing: the unique (deal, investor) index settles duplicates and races, so a
        # rejected recommend never sends a second email.
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="already_recommended")
    subject = f"{partner.name} has recommended a deal for you on Deal Marketplace"
    body = (
        deal_share_intro(partner.name, deal.title, payload.note)
        + f"View the deal here:\n\n{settings.frontend_base_url}/deals/{deal.id}\n"
    )
    try:
        await send_email(investor.email, subject, body)
    except Exception:
        logger.exception("Failed to send recommendation email")
        await db.rollback()
        raise HTTPException(status_code=502, detail="email_failed")
    await db.commit()
    await db.refresh(row)
    return RecommendationOut(investor_id=payload.investor_id, note=row.note, created_at=row.created_at)


@router.post("/me/deals/{deal_id}/sends", status_code=201, response_model=SendDealOut)
async def send_deal(
    deal_id: uuid.UUID,
    payload: SendDealIn,
    partner: User = Depends(partner_only),
    db: AsyncSession = Depends(get_session),
) -> SendDealOut:
    await _own_profile(db, partner)
    deal = await _shareable_deal(db, partner, deal_id)
    invite = await issue_invite(db, partner, payload.email, Role.investor, deal=deal, note=payload.note)
    db.add(
        DealRecommendation(
            partner_id=partner.id,
            deal_id=deal.id,
            kind=RecommendationKind.send,
            recipient_email=invite.email,
            invite_id=invite.id,
            note=payload.note,
        )
    )
    await db.commit()
    return SendDealOut(email=invite.email, expires_at=invite.expires_at)


# Feature 12: sourcer dashboard.

RECENT_RECOMMENDATIONS = 10
RECENT_BUYERS = 5


@router.get("/me/dashboard", response_model=DashboardOut)
async def my_dashboard(
    partner: User = Depends(partner_only), db: AsyncSession = Depends(get_session)
) -> DashboardOut:
    """The partner's recommendations, referred buyers and sales, always scoped to the session partner."""
    await _own_profile(db, partner)
    partner_id = partner.id
    now = await db.scalar(select(func.now()))
    assert now is not None

    mine = DealRecommendation.partner_id == partner_id
    is_send = DealRecommendation.kind == RecommendationKind.send
    counts = (
        await db.execute(
            select(
                func.count().filter(DealRecommendation.kind == RecommendationKind.recommend),
                func.count().filter(is_send),
                func.count().filter(is_send, DealRecommendation.investor_id.is_not(None)),
            ).where(mine)
        )
    ).one()
    recipient = aliased(User)
    recent = await db.execute(
        select(DealRecommendation, Deal.title, recipient.name)
        .join(Deal, Deal.id == DealRecommendation.deal_id)
        .outerjoin(recipient, recipient.id == DealRecommendation.investor_id)
        .where(mine)
        .order_by(DealRecommendation.created_at.desc(), DealRecommendation.id.desc())
        .limit(RECENT_RECOMMENDATIONS)
    )

    linked = InvestorAttribution.partner_id == partner_id
    buyer_counts = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(InvestorAttribution.created_at > now - timedelta(days=30)),
            ).where(linked)
        )
    ).one()
    buyers = await db.execute(
        select(User, InvestorAttribution.source, InvestorAttribution.created_at)
        .join(InvestorAttribution, InvestorAttribution.investor_id == User.id)
        .where(linked)
        .order_by(InvestorAttribution.created_at.desc(), User.id.desc())
        .limit(RECENT_BUYERS)
    )

    buyer = aliased(User)
    sales = (
        await db.execute(
            select(Deal.id, Deal.title, Deal.price_pence, buyer.name, Reservation.ended_at)
            .join(Reservation, Reservation.deal_id == Deal.id)
            .join(buyer, buyer.id == Reservation.investor_id)
            .join(InvestorAttribution, InvestorAttribution.investor_id == Reservation.investor_id)
            .where(linked, Reservation.status == ReservationStatus.completed)
            .order_by(Reservation.ended_at.desc(), Reservation.id.desc())
        )
    ).all()

    return DashboardOut(
        recommendations=DashboardRecommendationsOut(
            recommended=counts[0],
            sent=counts[1],
            joined=counts[2],
            recent=[
                DashboardRecommendationOut(
                    deal_id=row.deal_id,
                    deal_title=title,
                    kind=row.kind,
                    recipient=name if row.investor_id is not None else (row.recipient_email or ""),
                    joined=row.kind == RecommendationKind.send and row.investor_id is not None,
                    created_at=row.created_at,
                )
                for row, title, name in recent
            ],
        ),
        referred_buyers=DashboardBuyersOut(
            total=buyer_counts[0],
            last_30_days=buyer_counts[1],
            recent=[
                DashboardBuyerOut(user_id=user.id, name=user.name, email=user.email, source=source, linked_at=at)
                for user, source, at in buyers
            ],
        ),
        attributed_deals=DashboardDealsOut(
            total=len(sales),
            deals=[
                DashboardDealOut(deal_id=deal_id, title=title, price_pence=price, buyer_name=name, sold_at=sold_at)
                for deal_id, title, price, name, sold_at in sales
            ],
        ),
    )
