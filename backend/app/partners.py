import re
import unicodedata
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AttributionSource, PartnerProfile, Role

SLUG_MIN_LENGTH = 3
SLUG_MAX_LENGTH = 50
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FALLBACK_SLUG = "partner"

PHONE_RE = re.compile(r"^\+?[0-9(][0-9 ()-]{5,18}[0-9]$")
PHONE_MIN_DIGITS = 7


def slugify_name(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    slug = slug[:SLUG_MAX_LENGTH].rstrip("-")
    return slug if len(slug) >= SLUG_MIN_LENGTH else FALLBACK_SLUG


def pick_unique_slug(base: str, taken: set[str]) -> str:
    if base not in taken:
        return base
    n = 2
    while True:
        suffix = f"-{n}"
        candidate = base[: SLUG_MAX_LENGTH - len(suffix)].rstrip("-") + suffix
        if candidate not in taken:
            return candidate
        n += 1


async def unique_slug(db: AsyncSession, base: str) -> str:
    # Suffixing may trim the end of `base`, so match on a prefix short enough to cover every candidate.
    prefix = base[: SLUG_MAX_LENGTH - 6].rstrip("-")
    taken = set(
        await db.scalars(select(PartnerProfile.slug).where(PartnerProfile.slug.startswith(prefix)))
    )
    return pick_unique_slug(base, taken)


def is_valid_slug(slug: str) -> bool:
    return SLUG_MIN_LENGTH <= len(slug) <= SLUG_MAX_LENGTH and bool(SLUG_RE.fullmatch(slug))


def is_valid_phone(phone: str) -> bool:
    return bool(PHONE_RE.fullmatch(phone)) and sum(c.isdigit() for c in phone) >= PHONE_MIN_DIGITS


def resolve_attribution(
    role: Role,
    request_partner_id: uuid.UUID | None,
    inviter_id: uuid.UUID,
    inviter_role: Role,
    cookie_partner_id: uuid.UUID | None,
    shared_deal: bool = False,
) -> tuple[uuid.UUID, AttributionSource] | None:
    """First-touch partner for a newly created account; only investors are attributed.

    `shared_deal` marks an invite a partner sent with a deal (feature 10).
    """
    if role != Role.investor:
        return None
    if request_partner_id is not None:
        return request_partner_id, AttributionSource.landing_page
    if inviter_role == Role.partner:
        return inviter_id, AttributionSource.recommend_send if shared_deal else AttributionSource.invite
    if cookie_partner_id is not None:
        return cookie_partner_id, AttributionSource.landing_page
    return None
