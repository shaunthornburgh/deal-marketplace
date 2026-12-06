import pytest
from pydantic import ValidationError

from app.schemas import PartnerCriteriaPatch


def codes(*entries: str) -> list[dict]:
    return [{"code": entry} for entry in entries]


def test_location_codes_are_normalised() -> None:
    patch = PartnerCriteriaPatch(locations=[{"code": " m "}, {"code": "sw1a", "radius_km": 5}, {"code": "ls10"}])
    assert [(e.code, e.radius_km) for e in patch.locations] == [("M", None), ("SW1A", 5), ("LS10", None)]


def test_duplicate_codes_rejected() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        PartnerCriteriaPatch(locations=codes("M1", "m1"))


@pytest.mark.parametrize("entry", ["", "1M", "ABC", "M 1", "SW1A1AA", "XYZ1!", "M-1"])
def test_bad_outcode_entries_are_rejected(entry: str) -> None:
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(locations=codes(entry))


def test_too_many_locations_rejected() -> None:
    entries = [f"M{n}" for n in range(1, 10)] + [f"B{n}" for n in range(1, 50)]
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(locations=codes(*entries))


def test_tags_may_be_empty_but_must_be_known() -> None:
    assert PartnerCriteriaPatch(property_type_tags=[]).property_type_tags == []
    assert PartnerCriteriaPatch(property_type_tags=["permitted-development", "consented-sites", "permitted-development"]).property_type_tags == ["consented-sites", "permitted-development"]
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(property_type_tags=["castle"])


@pytest.mark.parametrize("old", ["retail", "office", "industrial", "mixed-use", "leisure", "hospitality", "land"])
def test_old_property_types_rejected_in_criteria(old: str) -> None:
    with pytest.raises(ValidationError, match="unknown property types"):
        PartnerCriteriaPatch(property_type_tags=[old])


def test_criteria_accept_all_types_in_canonical_order() -> None:
    tags = ["short-leases", "residential-blocks", "permitted-development", "consented-sites"]
    assert PartnerCriteriaPatch(property_type_tags=tags).property_type_tags == [
        "consented-sites",
        "permitted-development",
        "short-leases",
        "residential-blocks",
    ]


def test_fields_cannot_be_null_and_extra_forbidden() -> None:
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(uk_wide=None)
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(locations=None)
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(slug="pat")


@pytest.mark.parametrize(
    "entry",
    [
        {"code": "M", "radius_km": 10},  # area
        {"code": "ZZ9", "radius_km": 10},  # unknown outcode
        {"code": "M1", "radius_km": 0},
        {"code": "M1", "radius_km": -1},
        {"code": "M1", "radius_km": 1000.5},
        {"code": "M1", "centre_lat": 53.4},
    ],
)
def test_bad_location_radius_rejected(entry: dict) -> None:
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(locations=[entry])


def test_known_outcode_radius_accepted() -> None:
    assert PartnerCriteriaPatch(locations=[{"code": "M1", "radius_km": 1000}]).locations[0].radius_km == 1000


@pytest.mark.parametrize("field", ["outcodes", "centre_lat", "centre_lng", "radius_km"])
def test_removed_fields_rejected(field: str) -> None:
    from app.schemas import InvestorRequirementsPatch

    for model in (PartnerCriteriaPatch, InvestorRequirementsPatch):
        with pytest.raises(ValidationError):
            model(**{field: ["M1"] if field == "outcodes" else 1})


def test_oversized_location_list_rejected_quickly() -> None:
    import time

    entries = [{"code": "M1", "radius_km": 5}] * 20_000
    started = time.perf_counter()
    with pytest.raises(ValidationError, match="at most 50 locations"):
        PartnerCriteriaPatch(locations=entries)
    assert time.perf_counter() - started < 0.5
