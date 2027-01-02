import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Role(str, enum.Enum):
    operator = "operator"
    partner = "partner"
    investor = "investor"


role_enum = Enum(Role, name="user_role")


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    role: Mapped[Role] = mapped_column(role_enum)
    invited_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = _created_at()


class Invite(Base):
    __tablename__ = "invites"
    __table_args__ = (CheckConstraint("role <> 'operator'", name="ck_invites_role_not_operator"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(String(320), index=True)
    role: Mapped[Role] = mapped_column(role_enum)
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    invited_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = _created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    access_request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("access_requests.id"))
    # The deal a partner shared through this invite (feature 10).
    deal_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("deals.id", ondelete="SET NULL"))

    invited_by: Mapped[User] = relationship(foreign_keys=[invited_by_id], lazy="joined")


class LoginToken(Base):
    __tablename__ = "login_tokens"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    created_at: Mapped[datetime] = _created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    created_at: Mapped[datetime] = _created_at()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(lazy="joined")


class DealStatus(str, enum.Enum):
    available = "available"
    reserved = "reserved"
    sold = "sold"


class DealOrigin(str, enum.Enum):
    manual = "manual"
    agent = "agent"


class Deal(Base):
    __tablename__ = "deals"
    __table_args__ = (
        CheckConstraint("price_pence >= 1", name="ck_deals_price_positive"),
        CheckConstraint("yield_pct >= 0 AND yield_pct <= 100", name="ck_deals_yield_range"),
        CheckConstraint("cardinality(property_type_tags) > 0", name="ck_deals_tags_not_empty"),
        # A PD subtype only on Permitted Development deals (feature 14).
        CheckConstraint(
            "pd_subtype IS NULL OR (pd_subtype IN ('shops-with-uppers', 'office-blocks', 'other-class-e') "
            "AND 'permitted-development' = ANY(property_type_tags))",
            name="ck_deals_pd_subtype",
        ),
        # Agents have no user account; every manually created deal keeps its creator.
        CheckConstraint("origin = 'agent' OR created_by_id IS NOT NULL", name="ck_deals_creator_unless_agent"),
        # Agent pushes are keyed by their sourcing reference, so retries can't duplicate a deal.
        Index(
            "uq_deals_agent_source_reference",
            "source_reference",
            unique=True,
            postgresql_where=text("origin = 'agent'"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    title: Mapped[str] = mapped_column(String(200))
    price_pence: Mapped[int] = mapped_column(BigInteger)
    # Null only for agent-pushed deals that sent no yield (feature 13).
    yield_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    analysis_summary: Mapped[str] = mapped_column(Text, server_default="")
    # Structured multi-scenario analysis from agents (feature 17); DealAnalysis.model_dump() or null.
    analysis: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[DealStatus] = mapped_column(
        Enum(DealStatus, name="deal_status"), server_default=DealStatus.available.value
    )
    property_type_tags: Mapped[list[str]] = mapped_column(ARRAY(String(32)))
    pd_subtype: Mapped[str | None] = mapped_column(String(32))
    outcode: Mapped[str] = mapped_column(String(4), index=True)
    source_reference: Mapped[str | None] = mapped_column(String(100))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    origin: Mapped[DealOrigin] = mapped_column(
        Enum(DealOrigin, name="deal_origin"), server_default=DealOrigin.manual.value
    )
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _created_at()

    active_reservation: Mapped["Reservation | None"] = relationship(
        primaryjoin="and_(Deal.id == Reservation.deal_id, Reservation.status.in_(['pending', 'active']))",
        viewonly=True,
        uselist=False,
        lazy="selectin",
    )
    photos: Mapped[list["DealPhoto"]] = relationship(
        order_by="DealPhoto.created_at",
        lazy="selectin",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DealPhoto(Base):
    __tablename__ = "deal_photos"

    id: Mapped[uuid.UUID] = _uuid_pk()
    deal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(64))
    content_type: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = _created_at()


class PartnerProfile(Base):
    __tablename__ = "partner_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    slug: Mapped[str] = mapped_column(String(50), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    bio: Mapped[str] = mapped_column(Text, server_default="")
    property_type_tags: Mapped[list[str]] = mapped_column(ARRAY(String(32)), server_default="{}")
    # Narrows Permitted Development to these subtypes; empty means every subtype (feature 14).
    pd_subtypes: Mapped[list[str]] = mapped_column(ARRAY(String(32)), server_default="{}")
    # Location entries: [{"code": "M1", "radius_km": 10.0 | null}, ...] (feature 19).
    locations: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    uk_wide: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _created_at()

    user: Mapped[User] = relationship(lazy="joined")


class InviteChannel(str, enum.Enum):
    """How a visitor reached a partner's landing page (feature 9). `direct` covers no or unknown `via`."""

    link = "link"
    qr = "qr"
    share = "share"
    direct = "direct"


invite_channel_enum = Enum(InviteChannel, name="invite_channel")


class LandingVisit(Base):
    """A first visit to a partner's landing page from a new anonymous browser. No personal data."""

    __tablename__ = "landing_visits"
    __table_args__ = (Index("ix_landing_visits_partner_created", "partner_id", "created_at"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    channel: Mapped[InviteChannel] = mapped_column(invite_channel_enum)
    created_at: Mapped[datetime] = _created_at()


class AccessRequestStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    dismissed = "dismissed"


class AccessRequest(Base):
    __tablename__ = "access_requests"
    __table_args__ = (
        Index(
            "uq_access_requests_pending_partner_email",
            "partner_id",
            "email",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(320))
    phone: Mapped[str] = mapped_column(String(20))
    # Null for requests made before channels were tracked; reported as `direct`.
    channel: Mapped[InviteChannel | None] = mapped_column(invite_channel_enum)
    status: Mapped[AccessRequestStatus] = mapped_column(
        Enum(AccessRequestStatus, name="access_request_status"),
        server_default=AccessRequestStatus.pending.value,
    )
    created_at: Mapped[datetime] = _created_at()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AttributionSource(str, enum.Enum):
    landing_page = "landing_page"
    invite = "invite"
    recommend_send = "recommend_send"


class InvestorAttribution(Base):
    __tablename__ = "investor_attributions"

    investor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    source: Mapped[AttributionSource] = mapped_column(Enum(AttributionSource, name="attribution_source"))
    created_at: Mapped[datetime] = _created_at()


class InvestorRequirements(Base):
    """What a partner-linked investor wants (feature 19). No row means no requirements.

    The owning partner is not stored: it is always read from investor_attributions.
    """

    __tablename__ = "investor_requirements"

    investor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    property_type_tags: Mapped[list[str]] = mapped_column(ARRAY(String(32)), server_default="{}")
    pd_subtypes: Mapped[list[str]] = mapped_column(ARRAY(String(32)), server_default="{}")
    locations: Mapped[list[dict]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    updated_at: Mapped[datetime] = _created_at()


class ReservationStatus(str, enum.Enum):
    active = "active"
    expired = "expired"
    cancelled = "cancelled"
    released = "released"
    completed = "completed"
    pending = "pending"
    abandoned = "abandoned"


# Statuses that hold the deal: a pending payment or an active reservation.
HOLDING_STATUSES = (ReservationStatus.pending, ReservationStatus.active)


class DepositStatus(str, enum.Enum):
    pending = "pending"
    held = "held"
    captured = "captured"
    released = "released"


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        Index(
            "uq_reservations_active_deal",
            "deal_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'active')"),
        ),
        Index(
            "uq_reservations_active_investor",
            "investor_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'active')"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    deal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), index=True)
    investor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(ReservationStatus, name="reservation_status"),
        server_default=ReservationStatus.active.value,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Null for reservations made before deposits existed.
    deposit_status: Mapped[DepositStatus | None] = mapped_column(Enum(DepositStatus, name="deposit_status"))
    stripe_checkout_session_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(String(255), unique=True)

    investor: Mapped[User] = relationship(lazy="joined")


class RecommendationKind(str, enum.Enum):
    recommend = "recommend"
    send = "send"


class DealRecommendation(Base):
    """A partner recommending a deal to a linked investor, or emailing it to a non-user (feature 10)."""

    __tablename__ = "deal_recommendations"
    __table_args__ = (
        # An investor has one partner, so this is one recommendation per investor per deal.
        Index(
            "uq_deal_recommendations_deal_investor",
            "deal_id",
            "investor_id",
            unique=True,
            postgresql_where=text("investor_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    partner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    deal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"))
    kind: Mapped[RecommendationKind] = mapped_column(Enum(RecommendationKind, name="recommendation_kind"))
    investor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    recipient_email: Mapped[str | None] = mapped_column(String(320))
    invite_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invites.id", ondelete="SET NULL"))
    note: Mapped[str] = mapped_column(Text, server_default="")
    created_at: Mapped[datetime] = _created_at()
