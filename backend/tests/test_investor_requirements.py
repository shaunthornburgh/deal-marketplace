import pytest
from pydantic import ValidationError

from app.schemas import InvestorRequirementsPatch


def test_accepts_new_types_and_locations() -> None:
    patch = InvestorRequirementsPatch(
        property_type_tags=["short-leases", "consented-sites"],
        locations=[{"code": "m1", "radius_km": 10}, {"code": " sw "}],
    )
    assert patch.property_type_tags == ["consented-sites", "short-leases"]
    assert [(e.code, e.radius_km) for e in patch.locations] == [("M1", 10), ("SW", None)]


def test_empty_lists_allowed() -> None:
    patch = InvestorRequirementsPatch(property_type_tags=[], locations=[])
    assert patch.model_dump(exclude_unset=True) == {"property_type_tags": [], "locations": []}


@pytest.mark.parametrize(
    "body",
    [
        {"uk_wide": True},
        {"property_type_tags": ["retail"]},
        {"locations": [{"code": "NOT AN OUTCODE"}]},
        {"locations": [{"code": "SW", "radius_km": 5}]},
        {"outcodes": ["M1"]},
        {"radius_km": 25},
        {"centre_lat": 53.48, "centre_lng": -2.24},
        {"property_type_tags": None},
        {"locations": None},
    ],
)
def test_rejects_invalid(body: dict) -> None:
    with pytest.raises(ValidationError):
        InvestorRequirementsPatch(**body)
