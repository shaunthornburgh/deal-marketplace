import re
import uuid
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
    model_validator,
)

from app.deals import PROPERTY_TYPES
from app.models import AccessRequestStatus, DealStatus, ReservationStatus, Role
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


class InvitePreview(BaseModel):
    email: str
    role: Role
    invited_by_name: str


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
Lat = Annotated[float, Field(ge=-90, le=90)]
Lng = Annotated[float, Field(ge=-180, le=180)]
Summary = Annotated[str, Field(max_length=10_000)]
SourceRef = Annotated[
    Annotated[str, StringConstraints(max_length=100)] | None, BeforeValidator(_blank_to_none)
]


class DealIn(BaseModel):
    title: Title
    price_pence: PricePence
    yield_pct: YieldPct
    property_type_tags: Tags
    outcode: Outcode
    lat: Lat | None = None
    lng: Lng | None = None
    analysis_summary: Summary = ""
    source_reference: SourceRef = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _lat_lng_pair(self) -> Self:
        if (self.lat is None) != (self.lng is None):
            raise ValueError("lat and lng must be given together")
        return self


class DealPatch(BaseModel):
    title: Title | None = None
    price_pence: PricePence | None = None
    yield_pct: YieldPct | None = None
    property_type_tags: Tags | None = None
    outcode: Outcode | None = None
    lat: Lat | None = None
    lng: Lng | None = None
    analysis_summary: Summary | None = None
    source_reference: SourceRef = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _check(self) -> Self:
        sent = self.model_fields_set
        if ("lat" in sent) != ("lng" in sent) or (self.lat is None) != (self.lng is None):
            raise ValueError("lat and lng must be given together")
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
    expires_at: datetime
    is_mine: bool
    reserved_by: ReserverOut | None


class ReservationActionOut(BaseModel):
    deal_id: uuid.UUID
    status: DealStatus
    reservation_status: ReservationStatus
    expires_at: datetime
    ended_at: datetime | None


class DealOut(BaseModel):
    id: uuid.UUID
    title: str
    price_pence: int
    yield_pct: Decimal
    analysis_summary: str
    status: DealStatus
    property_type_tags: list[str]
    outcode: str
    lat: float | None
    lng: float | None
    source_reference: str | None
    photos: list[DealPhotoOut]
    reservation: DealReservationOut | None
    created_at: datetime
    updated_at: datetime


class DealFilters(BaseModel):
    property_type: Literal[PROPERTY_TYPES] | None = None  # type: ignore[valid-type]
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
MAX_OUTCODE_ENTRIES = 50


def _normalise_criteria_tags(value: list[str]) -> list[str]:
    unknown = set(value) - set(PROPERTY_TYPES)
    if unknown:
        raise ValueError(f"unknown property types: {', '.join(sorted(unknown))}")
    return [tag for tag in PROPERTY_TYPES if tag in value]


def _normalise_outcode_entries(value: list[str]) -> list[str]:
    entries: list[str] = []
    for raw in value:
        entry = raw.strip().upper()
        if not OUTCODE_ENTRY_RE.fullmatch(entry):
            raise ValueError(f"'{raw}' is not an outcode or postcode area such as M, SW or M1")
        if entry not in entries:
            entries.append(entry)
    if len(entries) > MAX_OUTCODE_ENTRIES:
        raise ValueError(f"at most {MAX_OUTCODE_ENTRIES} outcodes")
    return entries


CriteriaTags = Annotated[list[str], AfterValidator(_normalise_criteria_tags)]
OutcodeEntries = Annotated[list[str], AfterValidator(_normalise_outcode_entries)]
RadiusKm = Annotated[float, Field(gt=0, le=1000)]
RADIUS_FIELDS = ("centre_lat", "centre_lng", "radius_km")


class PartnerCriteria(BaseModel):
    property_type_tags: list[str] = []
    outcodes: list[str] = []
    uk_wide: bool = False
    centre_lat: float | None = None
    centre_lng: float | None = None
    radius_km: float | None = None

    model_config = {"from_attributes": True}

    @property
    def has_radius(self) -> bool:
        return self.radius_km is not None and self.centre_lat is not None and self.centre_lng is not None


class PartnerCriteriaPatch(BaseModel):
    property_type_tags: CriteriaTags | None = None
    outcodes: OutcodeEntries | None = None
    uk_wide: bool | None = None
    centre_lat: Lat | None = None
    centre_lng: Lng | None = None
    radius_km: RadiusKm | None = None

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _check(self) -> Self:
        sent = self.model_fields_set
        nulled = [name for name in ("property_type_tags", "outcodes", "uk_wide") if name in sent and getattr(self, name) is None]
        if nulled:
            raise ValueError(f"cannot be null: {', '.join(nulled)}")
        radius_sent = [name for name in RADIUS_FIELDS if name in sent]
        if radius_sent and len(radius_sent) != len(RADIUS_FIELDS):
            raise ValueError("centre_lat, centre_lng and radius_km must be sent together")
        if radius_sent and len({getattr(self, name) is None for name in RADIUS_FIELDS}) != 1:
            raise ValueError("centre_lat, centre_lng and radius_km must all be set or all be null")
        return self


PartnerRow.model_rebuild()
MyPartnerProfileOut.model_rebuild()
