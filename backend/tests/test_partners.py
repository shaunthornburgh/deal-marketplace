import uuid

import pytest

from app.models import AttributionSource, Role
from app.partners import (
    is_valid_phone,
    is_valid_slug,
    pick_unique_slug,
    resolve_attribution,
    slugify_name,
)


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Pat Partner", "pat-partner"),
        ("  Zoë O'Brien-Smith  ", "zoe-o-brien-smith"),
        ("ACME Property & Co.", "acme-property-co"),
        ("Jo", "partner"),
        ("!!!", "partner"),
        ("", "partner"),
        ("李明", "partner"),
    ],
)
def test_slugify_name(name: str, slug: str) -> None:
    assert slugify_name(name) == slug


def test_slugify_long_name_is_cut_without_trailing_hyphen() -> None:
    slug = slugify_name("a" * 49 + " b" + "c" * 20)
    assert len(slug) <= 50
    assert not slug.endswith("-")
    assert is_valid_slug(slug)


def test_pick_unique_slug_appends_suffixes() -> None:
    assert pick_unique_slug("pat", set()) == "pat"
    assert pick_unique_slug("pat", {"pat"}) == "pat-2"
    assert pick_unique_slug("pat", {"pat", "pat-2", "pat-3"}) == "pat-4"


def test_pick_unique_slug_keeps_max_length() -> None:
    base = "x" * 50
    slug = pick_unique_slug(base, {base})
    assert slug == "x" * 48 + "-2"
    assert is_valid_slug(slug)


@pytest.mark.parametrize("slug", ["pat-partner", "abc", "a1-b2", "x" * 50])
def test_valid_slugs(slug: str) -> None:
    assert is_valid_slug(slug)


@pytest.mark.parametrize("slug", ["ab", "x" * 51, "Pat", "pat--partner", "-pat", "pat-", "pat partner", "pat_partner"])
def test_invalid_slugs(slug: str) -> None:
    assert not is_valid_slug(slug)


@pytest.mark.parametrize("phone", ["07700 900123", "+44 7700 900123", "(020) 7946-0958", "0161496000"])
def test_valid_phones(phone: str) -> None:
    assert is_valid_phone(phone)


@pytest.mark.parametrize("phone", ["", "12345", "+44", "phone", "0770 090 abc", "07700 900123 ext", "+(44) 7700", "1 - - - - 2"])
def test_invalid_phones(phone: str) -> None:
    assert not is_valid_phone(phone)


PARTNER = uuid.uuid4()
OTHER_PARTNER = uuid.uuid4()
OPERATOR = uuid.uuid4()


def test_request_partner_wins() -> None:
    assert resolve_attribution(Role.investor, PARTNER, OTHER_PARTNER, Role.partner, OPERATOR) == (
        PARTNER,
        AttributionSource.landing_page,
    )


def test_partner_inviter_beats_cookie() -> None:
    assert resolve_attribution(Role.investor, None, PARTNER, Role.partner, OTHER_PARTNER) == (
        PARTNER,
        AttributionSource.invite,
    )


def test_operator_invite_uses_cookie() -> None:
    assert resolve_attribution(Role.investor, None, OPERATOR, Role.operator, PARTNER) == (
        PARTNER,
        AttributionSource.landing_page,
    )


def test_operator_invite_without_cookie_is_unattributed() -> None:
    assert resolve_attribution(Role.investor, None, OPERATOR, Role.operator, None) is None


def test_only_investors_are_attributed() -> None:
    assert resolve_attribution(Role.partner, PARTNER, OPERATOR, Role.operator, PARTNER) is None


def test_partner_invite_with_deal_is_recommend_send() -> None:
    assert resolve_attribution(Role.investor, None, PARTNER, Role.partner, OTHER_PARTNER, shared_deal=True) == (
        PARTNER,
        AttributionSource.recommend_send,
    )


def test_access_request_still_wins_over_shared_deal() -> None:
    assert resolve_attribution(Role.investor, PARTNER, OTHER_PARTNER, Role.partner, None, shared_deal=True) == (
        PARTNER,
        AttributionSource.landing_page,
    )


def test_operator_invite_with_deal_uses_cookie() -> None:
    assert resolve_attribution(Role.investor, None, OPERATOR, Role.operator, PARTNER, shared_deal=True) == (
        PARTNER,
        AttributionSource.landing_page,
    )
