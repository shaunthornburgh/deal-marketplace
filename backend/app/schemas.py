import re
import uuid
from collections import Counter
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    EmailStr,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.deals import MAX_PHOTOS_PER_DEAL, PD_SUBTYPES, PERMITTED_DEVELOPMENT, PROPERTY_TYPES
from app.geo import position
from app.models import (
    AccessRequestStatus,
    AttributionSource,
    DealOrigin,
    DealStatus,
    InviteChannel,
    RecommendationKind,
    ReservationStatus,
    Role,
)
from app.partners import is_valid_phone, is_valid_slug

NormalizedEmail = Annotated[EmailStr, AfterValidator(lambda v: v.strip().lower())]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    role: Role

    model_config = {"from_attributes": True}


class MagicLinkRequest(BaseModel):
    email: NormalizedEmail


class VerifyRequest(BaseModel):
    token: str


class InviteCreate(BaseModel):
    email: NormalizedEmail
    role: Literal["partner", "investor"]


class InviterOut(BaseModel):
    id: uuid.UUID
    name: str

    model_config = {"from_attributes": True}


class InviteOut(BaseModel):
    id: uuid.UUID
    email: str
    role: Role
    status: Literal["pending", "accepted", "expired"]
    created_at: datetime
    expires_at: datetime
    invited_by: InviterOut


class InviteDealOut(BaseModel):
    id: uuid.UUID
    title: str


class InvitePreview(BaseModel):
    email: str
    role: Role
    invited_by_name: str
    deal: InviteDealOut | None = None


class AcceptInvite(BaseModel):
    name: Name


OUTCODE_RE = re.compile(r"^[A-Z]{1,2}[0-9][0-9A-Z]?$")


def _normalise_outcode(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


def _check_outcode(value: str) -> str:
    if not OUTCODE_RE.fullmatch(value):
        raise ValueError("must be a UK outcode such as M1 or SW1A")
    return value


def _normalise_tags(value: list[str]) -> list[str]:
    unknown = set(value) - set(PROPERTY_TYPES)
    if unknown:
        raise ValueError(f"unknown property types: {', '.join(sorted(unknown))}")
    if not value:
        raise ValueError("choose at least one property type")
    return [tag for tag in PROPERTY_TYPES if tag in value]


def _blank_to_none(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
PricePence = Annotated[int, Field(ge=1)]
YieldPct = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]
Tags = Annotated[list[str], AfterValidator(_normalise_tags)]
Outcode = Annotated[str, BeforeValidator(_normalise_outcode), AfterValidator(_check_outcode)]
Summary = Annotated[str, Field(max_length=10_000)]
SourceRef = Annotated[
    Annotated[str, StringConstraints(max_length=100)] | None, BeforeValidator(_blank_to_none)
]
PdSubtype = Literal[PD_SUBTYPES]  # type: ignore[valid-type]


# Structured analysis (feature 17): label/value rows of display strings, formatted by the analyst.
def _text(min_length: int, max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)]


class AnalysisRow(BaseModel):
    label: _text(1, 80)  # type: ignore[valid-type]
    value: _text(1, 120)  # type: ignore[valid-type]

    model_config = {"extra": "forbid"}


class AnalysisComps(BaseModel):
    columns: Annotated[list[_text(1, 40)], Field(min_length=1, max_length=10)]  # type: ignore[valid-type]
    rows: Annotated[list[list[_text(0, 200)]], Field(max_length=50)] = []  # type: ignore[valid-type]

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _rectangular(self) -> Self:
        width = len(self.columns)
        for index, row in enumerate(self.rows):
            if len(row) != width:
                raise ValueError(f"comps row {index} has {len(row)} cells; expected {width}, one per column")
        return self


class AnalysisScenario(BaseModel):
    name: _text(1, 100)  # type: ignore[valid-type]
    summary: _text(0, 2000) = ""  # type: ignore[valid-type]
    metrics: Annotated[list[AnalysisRow], Field(max_length=30)] = []
    inputs: Annotated[list[AnalysisRow], Field(max_length=30)] = []
    assumptions: Annotated[list[_text(1, 500)], Field(max_length=30)] = []  # type: ignore[valid-type]
    risks: Annotated[list[_text(1, 500)], Field(max_length=30)] = []  # type: ignore[valid-type]
    comps: AnalysisComps | None = None
    # Plain-text prose (feature 20); line breaks are kept, nothing else is interpreted.
    narrative: _text(0, 5000) = ""  # type: ignore[valid-type]
    exit_logic: _text(0, 5000) = ""  # type: ignore[valid-type]
    methodology: _text(0, 5000) = ""  # type: ignore[valid-type]

    model_config = {"extra": "forbid"}


class DealAnalysis(BaseModel):
    scenarios: Annotated[list[AnalysisScenario], Field(min_length=1, max_length=10)]
    notes: _text(0, 5000) = ""  # type: ignore[valid-type]

    model_config = {"extra": "forbid"}


def check_pd_subtype(tags: list[str], subtype: str | None, *, required: bool) -> str | None:
    """A PD subtype needs the Permitted Development tag; `required` makes PD deals need one (feature 14)."""
    has_pd = PERMITTED_DEVELOPMENT in tags
    if subtype is not None and not has_pd:
        raise ValueError("a PD subtype needs the Permitted Development property type")
    if subtype is None and has_pd and required:
        raise ValueError("choose a PD subtype for a Permitted Development deal")
    return subtype


class DealIn(BaseModel):
    title: Title
    price_pence: PricePence
    yield_pct: YieldPct
    property_type_tags: Tags
    # validate_default so an omitted subtype is still checked against the tags.
    pd_subtype: Annotated[PdSubtype | None, Field(validate_default=True)] = None
    outcode: Outcode
    analysis_summary: Summary = ""
    source_reference: SourceRef = None

    model_config = {"extra": "forbid"}

    @field_validator("pd_subtype")
    @classmethod
    def _pd_subtype(cls, value: str | None, info: ValidationInfo) -> str | None:
        if "property_type_tags" not in info.data:  # The tags error is reported instead.
            return value
        return check_pd_subtype(info.data["property_type_tags"], value, required=True)


class DealPatch(BaseModel):
    title: Title | None = None
    price_pence: PricePence | None = None
    yield_pct: YieldPct | None = None
    property_type_tags: Tags | None = None
    # Checked against the merged deal in update_deal, since tags may come from the stored deal.
    pd_subtype: PdSubtype | None = None
    outcode: Outcode | None = None
    analysis_summary: Summary | None = None
    source_reference: SourceRef = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _check(self) -> Self:
        sent = self.model_fields_set
        required = {"title", "price_pence", "yield_pct", "property_type_tags", "outcode", "analysis_summary"}
        nulled = [name for name in required & sent if getattr(self, name) is None]
        if nulled:
            raise ValueError(f"cannot be null: {', '.join(sorted(nulled))}")
        return self


class DealPhotoOut(BaseModel):
    id: uuid.UUID
    url: str
    content_type: str


class ReserverOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str

    model_config = {"from_attributes": True}


class DealReservationOut(BaseModel):
    status: ReservationStatus
    expires_at: datetime
    is_mine: bool
    reserved_by: ReserverOut | None


class ReservationActionOut(BaseModel):
    deal_id: uuid.UUID
    status: DealStatus
    reservation_status: ReservationStatus
    expires_at: datetime
    ended_at: datetime | None
    # Only set by reserve: where to send the investor to place the deposit hold.
    checkout_url: str | None = None


class DealRecommendationOut(BaseModel):
    """Shown only to the investor a deal was recommended or sent to (feature 10)."""

    partner_name: str
    note: str
    created_at: datetime


class DealOut(BaseModel):
    id: uuid.UUID
    title: str
    price_pence: int
    yield_pct: Decimal | None
    origin: DealOrigin
    analysis_summary: str
    status: DealStatus
    property_type_tags: list[str]
    pd_subtype: str | None
    outcode: str
    source_reference: str | None
    photos: list[DealPhotoOut]
    reservation: DealReservationOut | None
    created_at: datetime
    updated_at: datetime
    recommendation: DealRecommendationOut | None = None


class DealDetailOut(DealOut):
    """GET /deals/{id} only: the structured analysis stays out of list and write responses."""

    analysis: DealAnalysis | None


class DealFilters(BaseModel):
    property_type: Literal[PROPERTY_TYPES] | None = None  # type: ignore[valid-type]
    pd_subtype: PdSubtype | None = None
    min_price_pence: Annotated[int, Field(ge=0)] | None = None
    max_price_pence: Annotated[int, Field(ge=0)] | None = None
    min_yield: Annotated[Decimal, Field(ge=0, le=100)] | None = None
    status: DealStatus | None = None
    outcode: Annotated[
        str, BeforeValidator(_normalise_outcode), StringConstraints(pattern=r"^[A-Z0-9]{1,4}$")
    ] | None = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _price_range(self) -> Self:
        if (
            self.min_price_pence is not None
            and self.max_price_pence is not None
            and self.min_price_pence > self.max_price_pence
        ):
            raise ValueError("min_price_pence must not exceed max_price_pence")
        return self


def _check_phone(value: str) -> str:
    if not is_valid_phone(value):
        raise ValueError("must be a phone number with at least 7 digits")
    return value


def _check_slug(value: str) -> str:
    if not is_valid_slug(value):
        raise ValueError("must be 3-50 lowercase letters, digits and single hyphens")
    return value


Phone = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20), AfterValidator(_check_phone)]
Bio = Annotated[str, Field(max_length=1_000)]
Slug = Annotated[str, StringConstraints(strip_whitespace=True), AfterValidator(_check_slug)]


class LandingOut(BaseModel):
    slug: str
    display_name: str
    bio: str

    model_config = {"from_attributes": True}


class MyPartnerProfileOut(LandingOut):
    criteria: "PartnerCriteria"


class AccessRequestIn(BaseModel):
    name: Name
    email: NormalizedEmail
    phone: Phone
    channel: InviteChannel = InviteChannel.direct

    model_config = {"extra": "forbid"}


class AccessRequestOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    phone: str
    status: AccessRequestStatus
    created_at: datetime
    decided_at: datetime | None

    model_config = {"from_attributes": True}


class PartnerProfilePatch(BaseModel):
    display_name: Name | None = None
    bio: Bio | None = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _no_nulls(self) -> Self:
        nulled = [name for name in self.model_fields_set if getattr(self, name) is None]
        if nulled:
            raise ValueError(f"cannot be null: {', '.join(sorted(nulled))}")
        return self


class PartnerRow(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    slug: str
    created_at: datetime
    criteria: "PartnerCriteria"


class PartnerSlugPatch(BaseModel):
    slug: Slug

    model_config = {"extra": "forbid"}


OUTCODE_ENTRY_RE = re.compile(r"^[A-Z]{1,2}([0-9][0-9A-Z]?)?$")
MAX_LOCATION_ENTRIES = 50
RadiusKm = Annotated[float, Field(gt=0, le=1000)]


def _normalise_criteria_tags(value: list[str]) -> list[str]:
    unknown = set(value) - set(PROPERTY_TYPES)
    if unknown:
        raise ValueError(f"unknown property types: {', '.join(sorted(unknown))}")
    return [tag for tag in PROPERTY_TYPES if tag in value]


def _normalise_pd_subtypes(value: list[str]) -> list[str]:
    unknown = set(value) - set(PD_SUBTYPES)
    if unknown:
        raise ValueError(f"unknown PD subtypes: {', '.join(sorted(unknown))}")
    return [subtype for subtype in PD_SUBTYPES if subtype in value]


def _normalise_location_code(raw: str) -> str:
    code = raw.strip().upper()
    if not OUTCODE_ENTRY_RE.fullmatch(code):
        raise ValueError(f"'{raw}' is not an outcode or postcode area such as M, SW or M1")
    return code


class Location(BaseModel):
    """A stored location entry: an outcode (M1) or postcode area (M), with an optional radius around an outcode."""

    code: str
    radius_km: float | None = None


class LocationIn(BaseModel):
    code: Annotated[str, AfterValidator(_normalise_location_code)]
    radius_km: RadiusKm | None = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _radius_needs_known_outcode(self) -> Self:
        if self.radius_km is not None:
            if self.code.isalpha():
                raise ValueError(f"a radius cannot be set on the postcode area {self.code}")
            if position(self.code) is None:
                raise ValueError(f"no position is known for {self.code}, so it cannot have a radius")
        return self


def _reject_long_location_lists(value: object) -> object:
    # Runs before each entry is validated, so an oversized list is rejected cheaply (F-20).
    if isinstance(value, list) and len(value) > MAX_LOCATION_ENTRIES:
        raise ValueError(f"at most {MAX_LOCATION_ENTRIES} locations")
    return value


def _check_locations(value: list[LocationIn]) -> list[LocationIn]:
    counts = Counter(entry.code for entry in value)
    duplicates = sorted(code for code, count in counts.items() if count > 1)
    if duplicates:
        raise ValueError(f"listed more than once: {', '.join(duplicates)}")
    return value


CriteriaTags = Annotated[list[str], AfterValidator(_normalise_criteria_tags)]
CriteriaPdSubtypes = Annotated[list[str], AfterValidator(_normalise_pd_subtypes)]
LocationEntries = Annotated[
    list[LocationIn], BeforeValidator(_reject_long_location_lists), AfterValidator(_check_locations)
]


class PartnerCriteria(BaseModel):
    property_type_tags: list[str] = []
    # Empty means every PD subtype (feature 14).
    pd_subtypes: list[str] = []
    locations: list[Location] = []
    uk_wide: bool = False

    model_config = {"from_attributes": True}


class PartnerCriteriaPatch(BaseModel):
    property_type_tags: CriteriaTags | None = None
    pd_subtypes: CriteriaPdSubtypes | None = None
    locations: LocationEntries | None = None
    uk_wide: bool | None = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_criteria_patch(self, ("property_type_tags", "pd_subtypes", "locations", "uk_wide"))
        return self


class InvestorRequirements(BaseModel):
    property_type_tags: list[str] = []
    pd_subtypes: list[str] = []
    locations: list[Location] = []

    model_config = {"from_attributes": True}


class InvestorRequirementsPatch(BaseModel):
    property_type_tags: CriteriaTags | None = None
    pd_subtypes: CriteriaPdSubtypes | None = None
    locations: LocationEntries | None = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_criteria_patch(self, ("property_type_tags", "pd_subtypes", "locations"))
        return self


def _check_criteria_patch(patch: BaseModel, not_nullable: tuple[str, ...]) -> None:
    """Shared rule for criteria and requirements patches: fields that are sent cannot be null."""
    sent = patch.model_fields_set
    nulled = [name for name in not_nullable if name in sent and getattr(patch, name) is None]
    if nulled:
        raise ValueError(f"cannot be null: {', '.join(nulled)}")


def patch_values(patch: BaseModel) -> dict:
    """The sent fields of a criteria or requirements patch, with location entries stored in full."""
    values = patch.model_dump(exclude_unset=True)
    if "locations" in values:
        values["locations"] = [entry.model_dump() for entry in getattr(patch, "locations")]
    return values


class LinkedInvestorOut(BaseModel):
    user_id: uuid.UUID
    name: str
    email: str
    linked_at: datetime
    requirements: InvestorRequirements


class MyRequirementsOut(BaseModel):
    partner_display_name: str
    requirements: InvestorRequirements


PartnerRow.model_rebuild()
MyPartnerProfileOut.model_rebuild()


class InviteLinkOut(BaseModel):
    url: str


class WindowCount(BaseModel):
    last_30_days: int
    all_time: int


class ChannelActivity(BaseModel):
    channel: InviteChannel
    visits: WindowCount
    requests: WindowCount
    joined: WindowCount


class InviteActivityOut(BaseModel):
    channels: list[ChannelActivity]


# Feature 10: partner recommend / send deal.
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class RecommendIn(BaseModel):
    investor_id: uuid.UUID
    note: Note = ""

    model_config = {"extra": "forbid"}


class SendDealIn(BaseModel):
    email: NormalizedEmail
    note: Note = ""

    model_config = {"extra": "forbid"}


class RecommendationOut(BaseModel):
    investor_id: uuid.UUID
    note: str
    created_at: datetime


class SendDealOut(BaseModel):
    email: str
    expires_at: datetime


class RecommendTargetOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    eligible: bool
    recommended_at: datetime | None


class RecommendTargetsOut(BaseModel):
    investors: list[RecommendTargetOut]


# Feature 12: sourcer dashboard.


class DashboardRecommendationOut(BaseModel):
    deal_id: uuid.UUID
    deal_title: str
    kind: RecommendationKind
    recipient: str
    joined: bool
    created_at: datetime


class DashboardRecommendationsOut(BaseModel):
    recommended: int
    sent: int
    joined: int
    recent: list[DashboardRecommendationOut]


class DashboardBuyerOut(BaseModel):
    user_id: uuid.UUID
    name: str
    email: str
    source: AttributionSource
    linked_at: datetime


class DashboardBuyersOut(BaseModel):
    total: int
    last_30_days: int
    recent: list[DashboardBuyerOut]


class DashboardDealOut(BaseModel):
    deal_id: uuid.UUID
    title: str
    price_pence: int
    buyer_name: str
    sold_at: datetime


class DashboardDealsOut(BaseModel):
    total: int
    deals: list[DashboardDealOut]


class DashboardOut(BaseModel):
    recommendations: DashboardRecommendationsOut
    referred_buyers: DashboardBuyersOut
    attributed_deals: DashboardDealsOut


# Feature 13: agent publish flow.


def _slug(item: object) -> object:
    return re.sub(r"[\s_-]+", "-", item.strip().lower()) if isinstance(item, str) else item


def _agent_property_types(value: object) -> object:
    """Accept the slugs or their display names ("Consented Sites"), case-insensitively."""
    if not isinstance(value, list):
        return value
    return [_slug(item) for item in value]


class AgentDealIn(BaseModel):
    title: Title
    price_pence: PricePence
    yield_pct: YieldPct | None = None
    property_types: Annotated[list[str], BeforeValidator(_agent_property_types), AfterValidator(_normalise_tags)]
    # Optional for agents, so pushes that predate feature 14 keep working.
    pd_subtype: Annotated[PdSubtype | None, BeforeValidator(_slug)] = None
    outcode: Outcode
    analysis_summary: Summary = ""
    source_reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    photo_urls: Annotated[
        list[Annotated[str, StringConstraints(max_length=2000)]], Field(max_length=MAX_PHOTOS_PER_DEAL)
    ] = []
    analysis: DealAnalysis | None = None

    model_config = {"extra": "forbid"}

    @field_validator("pd_subtype")
    @classmethod
    def _pd_subtype(cls, value: str | None, info: ValidationInfo) -> str | None:
        if "property_types" not in info.data:
            return value
        return check_pd_subtype(info.data["property_types"], value, required=False)


class AgentDealOut(BaseModel):
    deal_id: uuid.UUID
    url: str
