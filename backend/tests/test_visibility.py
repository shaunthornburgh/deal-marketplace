import pytest

from app.models import Deal
from app.schemas import PartnerCriteria
from app.visibility import NO_DEALS, deal_matches, distance_km, outcode_entry_matches

MANCHESTER = (53.4808, -2.2426)
LONDON = (51.5074, -0.1278)


def deal(tags: list[str], outcode: str, lat: float | None = None, lng: float | None = None) -> Deal:
    return Deal(property_type_tags=tags, outcode=outcode, lat=lat, lng=lng)


def criteria(**fields: object) -> PartnerCriteria:
    return PartnerCriteria(**fields)


def test_distance_london_manchester() -> None:
    assert distance_km(*LONDON, *MANCHESTER) == pytest.approx(262, abs=2)
    assert distance_km(*LONDON, *LONDON) == 0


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
    assert deal_matches(criteria(), deal(["short-leases"], "B1", *MANCHESTER))


def test_tags_only() -> None:
    sites = criteria(property_type_tags=["consented-sites", "residential-blocks"])
    assert deal_matches(sites, deal(["consented-sites", "short-leases"], "LS10"))
    assert not deal_matches(sites, deal(["permitted-development"], "LS10"))


def test_uk_wide_matches_anywhere() -> None:
    assert deal_matches(criteria(uk_wide=True), deal(["permitted-development"], "SW1A"))
    assert deal_matches(criteria(uk_wide=True, outcodes=["M"]), deal(["permitted-development"], "SW1A"))


def test_outcodes_only() -> None:
    north_west = criteria(outcodes=["M", "LS10"])
    assert deal_matches(north_west, deal(["permitted-development"], "M20"))
    assert deal_matches(north_west, deal(["permitted-development"], "LS10"))
    assert not deal_matches(north_west, deal(["permitted-development"], "LS1"))
    assert not deal_matches(north_west, deal(["permitted-development"], "ME1"))


def test_radius_only() -> None:
    around_manchester = criteria(centre_lat=MANCHESTER[0], centre_lng=MANCHESTER[1], radius_km=50)
    assert deal_matches(around_manchester, deal(["permitted-development"], "WA1", 53.39, -2.59))
    assert not deal_matches(around_manchester, deal(["permitted-development"], "SW1A", *LONDON))
    assert not deal_matches(around_manchester, deal(["permitted-development"], "M1"))


def test_geography_rules_are_alternatives() -> None:
    mixed = criteria(outcodes=["SW1A"], centre_lat=MANCHESTER[0], centre_lng=MANCHESTER[1], radius_km=10)
    assert deal_matches(mixed, deal(["permitted-development"], "SW1A"))
    assert deal_matches(mixed, deal(["permitted-development"], "M1", *MANCHESTER))
    assert not deal_matches(mixed, deal(["permitted-development"], "LS10", 53.79, -1.54))


def test_tags_and_geography_both_required() -> None:
    sites_m = criteria(property_type_tags=["consented-sites"], outcodes=["M"])
    assert deal_matches(sites_m, deal(["consented-sites"], "M1"))
    assert not deal_matches(sites_m, deal(["permitted-development"], "M1"))
    assert not deal_matches(sites_m, deal(["consented-sites"], "SW1A"))


def test_fail_closed_scope_matches_nothing() -> None:
    assert not deal_matches(NO_DEALS, deal(["consented-sites"], "M1", *MANCHESTER))
