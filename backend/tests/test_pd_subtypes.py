"""Feature 14: PD subtypes in schemas and visibility matching."""
import pytest
from pydantic import ValidationError

from app.models import Deal
from app.schemas import AgentDealIn, DealIn, DealPatch, PartnerCriteria, PartnerCriteriaPatch
from app.visibility import deal_matches

PD = "permitted-development"


def deal_in(**overrides: object) -> dict:
    body = {"title": "T", "price_pence": 100, "yield_pct": "5", "property_type_tags": [PD], "outcode": "M1"}
    body.update(overrides)
    return body


def error_locs(err: ValidationError) -> list[tuple]:
    return [e["loc"] for e in err.errors()]


def test_pd_deal_needs_a_subtype() -> None:
    with pytest.raises(ValidationError) as err:
        DealIn(**deal_in())
    assert error_locs(err.value) == [("pd_subtype",)]


def test_pd_deal_with_subtype() -> None:
    assert DealIn(**deal_in(pd_subtype="office-blocks")).pd_subtype == "office-blocks"


def test_subtype_without_pd_is_rejected() -> None:
    with pytest.raises(ValidationError) as err:
        DealIn(**deal_in(property_type_tags=["short-leases"], pd_subtype="office-blocks"))
    assert error_locs(err.value) == [("pd_subtype",)]


def test_non_pd_deal_needs_no_subtype() -> None:
    assert DealIn(**deal_in(property_type_tags=["short-leases"])).pd_subtype is None


def test_unknown_subtype_is_rejected() -> None:
    with pytest.raises(ValidationError) as err:
        DealIn(**deal_in(pd_subtype="castles"))
    assert ("pd_subtype",) in error_locs(err.value)


def test_patch_accepts_subtype_alone() -> None:
    assert DealPatch(pd_subtype="other-class-e").pd_subtype == "other-class-e"


def agent_in(**overrides: object) -> dict:
    body = {"title": "T", "price_pence": 100, "property_types": [PD], "outcode": "M1", "source_reference": "R"}
    body.update(overrides)
    return body


def test_agent_subtype_is_optional() -> None:
    assert AgentDealIn(**agent_in()).pd_subtype is None


@pytest.mark.parametrize("raw", ["office-blocks", "Office blocks", "OFFICE_BLOCKS"])
def test_agent_subtype_accepts_display_names(raw: str) -> None:
    assert AgentDealIn(**agent_in(pd_subtype=raw)).pd_subtype == "office-blocks"


def test_agent_subtype_needs_pd() -> None:
    with pytest.raises(ValidationError) as err:
        AgentDealIn(**agent_in(property_types=["short-leases"], pd_subtype="office-blocks"))
    assert error_locs(err.value) == [("pd_subtype",)]


def test_criteria_subtypes_are_normalised_and_checked() -> None:
    patch = PartnerCriteriaPatch(pd_subtypes=["other-class-e", "shops-with-uppers"])
    assert patch.pd_subtypes == ["shops-with-uppers", "other-class-e"]
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(pd_subtypes=["castles"])
    with pytest.raises(ValidationError):
        PartnerCriteriaPatch(pd_subtypes=None)


def deal(tags: list[str], subtype: str | None = None) -> Deal:
    return Deal(property_type_tags=tags, pd_subtype=subtype, outcode="M1")


@pytest.mark.parametrize(
    ("chosen", "deal_tags", "deal_subtype", "expected"),
    [
        ([], [PD], "office-blocks", True),  # No subtypes chosen covers every subtype.
        (["office-blocks"], [PD], "office-blocks", True),
        (["office-blocks", "other-class-e"], [PD], "other-class-e", True),
        (["office-blocks"], [PD], "shops-with-uppers", False),
        (["office-blocks"], [PD], None, True),  # Deals without a subtype stay visible.
    ],
)
def test_pd_matching(chosen: list[str], deal_tags: list[str], deal_subtype: str | None, expected: bool) -> None:
    criteria = PartnerCriteria(property_type_tags=[PD], pd_subtypes=chosen)
    assert deal_matches(criteria, deal(deal_tags, deal_subtype)) is expected


def test_other_tag_still_matches_when_subtype_is_not_chosen() -> None:
    criteria = PartnerCriteria(property_type_tags=[PD, "short-leases"], pd_subtypes=["office-blocks"])
    assert deal_matches(criteria, deal([PD, "short-leases"], "shops-with-uppers"))
    assert not deal_matches(criteria, deal([PD, "consented-sites"], "shops-with-uppers"))


def test_criteria_without_types_ignore_subtypes() -> None:
    assert deal_matches(PartnerCriteria(), deal([PD], "shops-with-uppers"))
