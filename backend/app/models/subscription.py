"""Subscription and billing models."""

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import BaseModel, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.organization import Organization


class PlanTier(enum.StrEnum):
    """Subscription plan tiers."""

    FREE = "free"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


class Plan(BaseModel):
    """Subscription plan definition."""

    __tablename__ = "plan_tiers"

    name: Mapped[PlanTier] = mapped_column(
        Enum(PlanTier, name="plan_tier"),
        unique=True,
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    max_documents: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    max_rag_queries_per_month: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    max_storage_gb: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    price_usd_monthly: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    features: Mapped[list] = mapped_column(
        JSON,
        default=list,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    # Relationships
    subscriptions: Mapped[list["OrganizationSubscription"]] = relationship(
        "OrganizationSubscription",
        back_populates="plan",
    )

    def __repr__(self) -> str:
        return f"<Plan {self.name}>"


class SubscriptionStatus(enum.StrEnum):
    """Subscription status types."""

    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELED = "canceled"
    UNPAID = "unpaid"


class OrganizationSubscription(BaseModel):
    """Organization subscription model."""

    __tablename__ = "organization_subscriptions"

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("plan_tiers.id"),
        nullable=False,
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        index=True,
    )
    stripe_subscription_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        Enum(SubscriptionStatus, name="subscription_status"),
        default=SubscriptionStatus.TRIALING,
        nullable=False,
    )
    trial_ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    current_period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    current_period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    # Relationships
    organization: Mapped["Organization"] = relationship(
        "Organization",
        back_populates="subscription",
    )
    plan: Mapped["Plan"] = relationship(
        "Plan",
        back_populates="subscriptions",
    )

    def __repr__(self) -> str:
        return f"<OrganizationSubscription org={self.org_id} status={self.status}>"


class OrganizationUsage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization usage tracking per billing period."""

    __tablename__ = "organization_usage"
    __table_args__ = (UniqueConstraint("org_id", "period_start", name="uq_org_period"),)

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    document_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    storage_bytes: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        nullable=False,
    )
    rag_query_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    search_query_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    embedding_tokens_used: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    llm_tokens_in: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    llm_tokens_out: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<OrganizationUsage org={self.org_id} period={self.period_start}>"


# Import for type hints
