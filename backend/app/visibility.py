import logging
import math
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Deal, InvestorAttribution, PartnerProfile, Role, User
from app.schemas import PartnerCriteria

logger = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371.0088
OUTCODE_AREA_RE = re.compile(r"^[A-Z]+")

# An investor whose partner has no profile sees nothing rather than everything (fail closed).
NO_DEALS = PartnerCriteria(uk_wide=False, outcodes=["!"])


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def outcode_entry_matches(entry: str, outcode: str) -> bool:
    """`M` (letters only) is a postcode area and matches M1, M20 but not ME1; `M1` must match exactly."""
    if entry.isalpha():
        area = OUTCODE_AREA_RE.match(outcode)
        return area is not None and area.group() == entry
    return entry == outcode


def deal_matches(criteria: PartnerCriteria, deal: Deal) -> bool:
    if criteria.property_type_tags and not set(criteria.property_type_tags) & set(deal.property_type_tags):
        return False
    geography_set = criteria.uk_wide or bool(criteria.outcodes) or criteria.has_radius
    if not geography_set or criteria.uk_wide:
        return True
    if any(outcode_entry_matches(entry, deal.outcode) for entry in criteria.outcodes):
        return True
    if criteria.has_radius and deal.lat is not None and deal.lng is not None:
        assert criteria.centre_lat is not None and criteria.centre_lng is not None
        assert criteria.radius_km is not None
        return distance_km(criteria.centre_lat, criteria.centre_lng, deal.lat, deal.lng) <= criteria.radius_km
    return False


async def viewer_criteria(db: AsyncSession, user: User) -> PartnerCriteria | None:
    """The criteria limiting what `user` may see, or None for unrestricted."""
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
        return NO_DEALS
    return PartnerCriteria.model_validate(profile)
