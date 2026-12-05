import pytest
from pydantic import ValidationError

from app.schemas import PartnerCriteriaPatch


def test_outcode_entries_are_normalised_and_deduplicated() -> None:
    patch = PartnerCriteriaPatch(outcodes=[" m ", "sw1a", "M", "ls10"])
    assert patch.outcodes == ["M", "SW1A", "LS10"]


@pytest.mark.parametrize("entry", ["", "1M", "ABC", "M 1", "SW1A1AA", "XYZ1!", "M-1"])
def test_bad_outcode_entries_are_rejected(entry: str) -> None:
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(outcodes=[entry])


def test_too_many_outcodes_rejected() -> None:
    entries = [f"M{n}" for n in range(1, 10)] + [f"B{n}" for n in range(1, 50)]
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(outcodes=entries)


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


def test_radius_fields_go_together() -> None:
    patch = PartnerCriteriaPatch(centre_lat=53.48, centre_lng=-2.24, radius_km=25)
    assert patch.radius_km == 25
    cleared = PartnerCriteriaPatch(centre_lat=None, centre_lng=None, radius_km=None)
    assert cleared.model_fields_set == {"centre_lat", "centre_lng", "radius_km"}
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(radius_km=25)
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(centre_lat=53.48, centre_lng=-2.24, radius_km=None)


@pytest.mark.parametrize("radius", [0, -1, 1000.5])
def test_radius_range(radius: float) -> None:
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(centre_lat=53.48, centre_lng=-2.24, radius_km=radius)


@pytest.mark.parametrize(("lat", "lng"), [(91, 0), (-91, 0), (0, 181), (0, -181)])
def test_centre_ranges(lat: float, lng: float) -> None:
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(centre_lat=lat, centre_lng=lng, radius_km=10)


def test_non_radius_fields_cannot_be_null_and_extra_forbidden() -> None:
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(uk_wide=None)
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(outcodes=None)
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(slug="pat")
