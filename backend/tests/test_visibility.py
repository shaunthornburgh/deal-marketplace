import pytest

from app.models import Deal
from app.schemas import Location, PartnerCriteria
from app.visibility import NO_DEALS, deal_matches, deal_visible, outcode_entry_matches



def deal(tags: list[str], outcode: str) -> Deal:
    return Deal(property_type_tags=tags, outcode=outcode)


def criteria(**fields: object) -> PartnerCriteria:
    return PartnerCriteria(**fields)


def locs(*codes: str, radius_km: float | None = None) -> list[Location]:
    return [Location(code=code, radius_km=radius_km) for code in codes]


@pytest.mark.parametrize(
    ("entry", "outcode", "expected"),
    [
        ("M", "M1", True),
        ("M", "M20", True),
        ("M", "ME1", False),
        ("SW", "SW1A", True),
        ("SW", "S1", False),
        ("M1", "M1", True),
        ("M1", "M11", False),
        ("SW1A", "SW1A", True),
        ("SW1A", "SW1", False),
    ],
)
def test_outcode_entry_matches(entry: str, outcode: str, expected: bool) -> None:
    assert outcode_entry_matches(entry, outcode) is expected


def test_empty_criteria_matches_everything() -> None:
    assert deal_matches(criteria(), deal(["permitted-development"], "SW1A"))
    assert deal_matches(criteria(), deal(["short-leases"], "B1"))


def test_tags_only() -> None:
    sites = criteria(property_type_tags=["consented-sites", "residential-blocks"])
    assert deal_matches(sites, deal(["consented-sites", "short-leases"], "LS10"))
    assert not deal_matches(sites, deal(["permitted-development"], "LS10"))


def test_uk_wide_matches_anywhere() -> None:
    assert deal_matches(criteria(uk_wide=True), deal(["permitted-development"], "SW1A"))
    assert deal_matches(criteria(uk_wide=True, locations=locs("M")), deal(["permitted-development"], "SW1A"))


def test_locations_without_radius() -> None:
    north_west = criteria(locations=locs("M", "LS10"))
    assert deal_matches(north_west, deal(["permitted-development"], "M20"))
    assert deal_matches(north_west, deal(["permitted-development"], "LS10"))
    assert not deal_matches(north_west, deal(["permitted-development"], "LS1"))
    assert not deal_matches(north_west, deal(["permitted-development"], "ME1"))


def test_tags_and_geography_both_required() -> None:
    sites_m = criteria(property_type_tags=["consented-sites"], locations=locs("M"))
    assert deal_matches(sites_m, deal(["consented-sites"], "M1"))
    assert not deal_matches(sites_m, deal(["permitted-development"], "M1"))
    assert not deal_matches(sites_m, deal(["consented-sites"], "SW1A"))


def test_fail_closed_scope_matches_nothing() -> None:
    assert not deal_matches(NO_DEALS, deal(["consented-sites"], "M1"))


def test_deal_visible_requires_every_entry() -> None:
    partner = criteria(property_type_tags=["consented-sites", "short-leases"], locations=locs("M"))
    requirements = criteria(property_type_tags=["short-leases"])
    assert deal_visible([partner, requirements], deal(["short-leases"], "M1"))
    assert not deal_visible([partner, requirements], deal(["consented-sites"], "M1"))
    # Requirements can never widen: a deal outside the partner's area stays hidden.
    assert not deal_visible([partner, criteria(locations=locs("SW"))], deal(["short-leases"], "SW1A"))


def test_empty_requirements_change_nothing() -> None:
    partner = criteria(locations=locs("M"))
    for d in (deal(["consented-sites"], "M1"), deal(["short-leases"], "SW1A")):
        assert deal_visible([partner, criteria()], d) == deal_visible([partner], d)


def test_radius_around_outcode() -> None:
    near_m1 = criteria(locations=locs("M1", radius_km=10))
    assert deal_matches(near_m1, deal(["short-leases"], "M1"))
    assert deal_matches(near_m1, deal(["short-leases"], "M20"))  # about 6 km from M1
    assert not deal_matches(near_m1, deal(["short-leases"], "SW1A"))
    tight = criteria(locations=locs("M1", radius_km=1))
    assert not deal_matches(tight, deal(["short-leases"], "M20"))


def test_radius_entries_mix_with_exact_and_area() -> None:
    mixed = criteria(locations=[Location(code="M1", radius_km=10), Location(code="LS10"), Location(code="SW")])
    assert deal_matches(mixed, deal(["short-leases"], "M20"))
    assert deal_matches(mixed, deal(["short-leases"], "LS10"))
    assert deal_matches(mixed, deal(["short-leases"], "SW1A"))
    assert not deal_matches(mixed, deal(["short-leases"], "LS1"))


def test_unknown_deal_outcode_matches_exactly_only() -> None:
    assert not deal_matches(criteria(locations=locs("M1", radius_km=500)), deal(["short-leases"], "ZZ9"))
    assert deal_matches(criteria(locations=locs("ZZ9")), deal(["short-leases"], "ZZ9"))


def test_requirement_radius_cannot_widen() -> None:
    partner = criteria(locations=locs("M1"))
    wide = criteria(locations=locs("M1", radius_km=50))
    assert deal_visible([partner, wide], deal(["short-leases"], "M1"))
    assert not deal_visible([partner, wide], deal(["short-leases"], "M20"))
