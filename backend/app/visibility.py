import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deals import PERMITTED_DEVELOPMENT
from app.geo import distance_km
from app.models import Deal, InvestorAttribution, InvestorRequirements, PartnerProfile, Role, User
from app.schemas import Location, PartnerCriteria

logger = logging.getLogger(__name__)

OUTCODE_AREA_RE = re.compile(r"^[A-Z]+")

# An investor whose partner has no profile sees nothing rather than everything (fail closed).
NO_DEALS = PartnerCriteria(uk_wide=False, locations=[Location(code="!")])


def outcode_entry_matches(entry: str, outcode: str) -> bool:
    """`M` (letters only) is a postcode area and matches M1, M20 but not ME1; `M1` must match exactly."""
    if entry.isalpha():
        area = OUTCODE_AREA_RE.match(outcode)
        return area is not None and area.group() == entry
    return entry == outcode


def location_matches(location: Location, outcode: str) -> bool:
    """Area and exact matching as before, or within the entry's radius of the deal's outcode."""
    if outcode_entry_matches(location.code, outcode):
        return True
    if location.radius_km is None:
        return False
    distance = distance_km(location.code, outcode)
    return distance is not None and distance <= location.radius_km


def matching_types(criteria: PartnerCriteria, deal: Deal) -> set[str]:
    """The criteria's types the deal has. PD only counts when the deal's subtype is chosen, or
    when no subtypes are chosen, or when the deal has no subtype yet (feature 14)."""
    matched = set(criteria.property_type_tags) & set(deal.property_type_tags)
    if (
        PERMITTED_DEVELOPMENT in matched
        and criteria.pd_subtypes
        and deal.pd_subtype is not None
        and deal.pd_subtype not in criteria.pd_subtypes
    ):
        matched.discard(PERMITTED_DEVELOPMENT)
    return matched


def deal_matches(criteria: PartnerCriteria, deal: Deal) -> bool:
    if criteria.property_type_tags and not matching_types(criteria, deal):
        return False
    # No locations, or UK-wide, matches every location.
    if criteria.uk_wide or not criteria.locations:
        return True
    return any(location_matches(entry, deal.outcode) for entry in criteria.locations)


def deal_visible(criteria: list[PartnerCriteria], deal: Deal) -> bool:
    """A deal is visible only when it matches every entry (partner criteria and investor requirements)."""
    return all(deal_matches(entry, deal) for entry in criteria)


async def viewer_criteria(db: AsyncSession, user: User) -> list[PartnerCriteria] | None:
    """The criteria limiting what `user` may see, all of which must match, or None for unrestricted."""
    if user.role == Role.operator:
        return None
    if user.role == Role.partner:
        partner_id = user.id
    else:
        partner_id = await db.scalar(
            select(InvestorAttribution.partner_id).where(InvestorAttribution.investor_id == user.id)
        )
        if partner_id is None:
            return None
    profile = await db.get(PartnerProfile, partner_id)
    if profile is None:
        logger.warning("Partner %s has no profile; showing no deals to %s", partner_id, user.id)
        return [NO_DEALS]
    if user.role == Role.partner:
        return [PartnerCriteria.model_validate(profile)]
    return investor_criteria(profile, await db.get(InvestorRequirements, user.id))


def investor_criteria(
    profile: PartnerProfile, requirements: InvestorRequirements | None
) -> list[PartnerCriteria]:
    """A linked investor's criteria: their partner's, narrowed by their own requirements when set."""
    criteria = [PartnerCriteria.model_validate(profile)]
    # Requirements can only narrow: they are an extra entry that must also match.
    if requirements is not None:
        criteria.append(
            PartnerCriteria(
                property_type_tags=requirements.property_type_tags,
                pd_subtypes=requirements.pd_subtypes,
                locations=requirements.locations,
                uk_wide=False,
            )
        )
    return criteria
