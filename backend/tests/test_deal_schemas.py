from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas import DealFilters, DealIn, DealPatch

VALID = {
    "title": "  Corner retail unit  ",
    "price_pence": 25_000_000,
    "yield_pct": "6.5",
    "property_type_tags": ["permitted-development", "consented-sites", "permitted-development"],
    "outcode": " sw1a ",
    "pd_subtype": "office-blocks",
}


def deal(**overrides: object) -> DealIn:
    body = {**VALID, **overrides}
    # Feature 14: only Permitted Development deals carry (and need) a subtype.
    if "permitted-development" not in body["property_type_tags"] and "pd_subtype" not in overrides:
        del body["pd_subtype"]
    return DealIn(**body)


def test_valid_deal_is_normalised() -> None:
    d = deal()
    assert d.title == "Corner retail unit"
    assert d.outcode == "SW1A"
    assert d.property_type_tags == ["consented-sites", "permitted-development"]
    assert d.yield_pct == Decimal("6.5")
    assert d.analysis_summary == ""
    assert d.source_reference is None


@pytest.mark.parametrize("outcode", ["M1", "B33", "EC1A", "w1"])
def test_outcodes_accepted(outcode: str) -> None:
    assert deal(outcode=outcode).outcode == outcode.upper()


@pytest.mark.parametrize("outcode", ["", "1M", "SW1A1AA", "ABC1", "M 1"])
def test_outcodes_rejected(outcode: str) -> None:
    with pytest.raises(ValidationError):
        deal(outcode=outcode)


@pytest.mark.parametrize("tags", [[], ["castle"], ["consented-sites", "castle"]])
def test_tags_must_be_known_and_non_empty(tags: list[str]) -> None:
    with pytest.raises(ValidationError):
        deal(property_type_tags=tags)


@pytest.mark.parametrize("tag", ["consented-sites", "permitted-development", "short-leases", "residential-blocks"])
def test_each_property_type_accepted(tag: str) -> None:
    assert deal(property_type_tags=[tag]).property_type_tags == [tag]


@pytest.mark.parametrize("old", ["retail", "office", "industrial", "mixed-use", "leisure", "hospitality", "land"])
def test_old_property_types_rejected(old: str) -> None:
    with pytest.raises(ValidationError, match="unknown property types"):
        deal(property_type_tags=[old])


def test_tags_follow_canonical_order() -> None:
    tags = ["residential-blocks", "consented-sites", "short-leases", "permitted-development"]
    assert deal(property_type_tags=tags).property_type_tags == [
        "consented-sites",
        "permitted-development",
        "short-leases",
        "residential-blocks",
    ]


@pytest.mark.parametrize("field", ["lat", "lng"])
def test_coordinates_are_rejected(field: str) -> None:
    with pytest.raises(ValidationError):
        deal(**{field: 53.48})
    with pytest.raises(ValidationError):
        DealPatch(**{field: 53.48})


@pytest.mark.parametrize("value", ["-0.01", "100.01", "6.555"])
def test_yield_bounds_and_precision(value: str) -> None:
    with pytest.raises(ValidationError):
        deal(yield_pct=value)


@pytest.mark.parametrize("price", [0, -100])
def test_price_must_be_positive(price: int) -> None:
    with pytest.raises(ValidationError):
        deal(price_pence=price)


def test_blank_source_reference_becomes_none() -> None:
    assert deal(source_reference="   ").source_reference is None
    assert deal(source_reference=" SC-12 ").source_reference == "SC-12"


def test_patch_rejects_null_required() -> None:
    with pytest.raises(ValidationError):
        DealPatch(title=None)


def test_filters_reject_inverted_price_range() -> None:
    assert DealFilters(min_price_pence=100, max_price_pence=100).max_price_pence == 100
    with pytest.raises(ValidationError):
        DealFilters(min_price_pence=200, max_price_pence=100)


def test_filters_validate_outcode_and_property_type() -> None:
    assert DealFilters(outcode=" sw1 ").outcode == "SW1"
    with pytest.raises(ValidationError):
        DealFilters(outcode="SW-1")
    with pytest.raises(ValidationError):
        DealFilters(property_type="castle")
