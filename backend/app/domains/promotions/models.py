"""SQLAlchemy models for campaigns, campaign rules, promotions, and coupons."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from backend.app.domains.retailers.models import Retailer
    from backend.app.domains.risk.models import AppliedFix
    from backend.app.domains.simulation.models import Simulation


class Campaign(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Retail promotional campaign tested before launch."""

    __tablename__ = "campaigns"
    __table_args__ = (
        UniqueConstraint("retailer_id", "code", name="uq_campaigns_retailer_code"),
        Index("ix_campaigns_retailer_status", "retailer_id", "status"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    campaign_type: Mapped[str] = mapped_column(String(64), nullable=False, default="seasonal_sale")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    allow_stacking: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_discount_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("40.00")
    )
    min_margin_floor_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("15.00")
    )
    structured_config: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    parser_provider: Mapped[str] = mapped_column(
        String(64), nullable=False, default="manual"
    )
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    retailer: Mapped["Retailer"] = relationship(back_populates="campaigns")
    rules: Mapped[list["CampaignRule"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )
    promotions: Mapped[list["Promotion"]] = relationship(back_populates="campaign")
    simulations: Mapped[list["Simulation"]] = relationship(back_populates="campaign")


class CampaignRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structured business rule attached to a campaign."""

    __tablename__ = "campaign_rules"
    __table_args__ = (
        UniqueConstraint("campaign_id", "rule_code", name="uq_campaign_rules_code"),
        Index("ix_campaign_rules_retailer_type", "retailer_id", "rule_type"),
    )

    campaign_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("campaigns.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rule_config: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    campaign: Mapped["Campaign"] = relationship(back_populates="rules")
    applied_fixes: Mapped[list["AppliedFix"]] = relationship(back_populates="campaign_rule")


class Promotion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Promotional discount definition usable across channels."""

    __tablename__ = "promotions"
    __table_args__ = (
        UniqueConstraint("retailer_id", "code", name="uq_promotions_retailer_code"),
        Index("ix_promotions_campaign_active", "campaign_id", "is_active"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("campaigns.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    discount_type: Mapped[str] = mapped_column(String(32), nullable=False, default="percentage")
    discount_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    stackable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    applicable_channel: Mapped[str] = mapped_column(String(32), nullable=False, default="all")
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    retailer: Mapped["Retailer"] = relationship(back_populates="promotions")
    campaign: Mapped["Campaign | None"] = relationship(back_populates="promotions")
    coupons: Mapped[list["Coupon"]] = relationship(
        back_populates="promotion", cascade="all, delete-orphan"
    )


class Coupon(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Redeemable coupon code linked to a promotion."""

    __tablename__ = "coupons"
    __table_args__ = (
        UniqueConstraint("retailer_id", "code", name="uq_coupons_retailer_code"),
        Index("ix_coupons_promotion_active", "promotion_id", "is_active"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    promotion_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("promotions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    single_use: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_uses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uses_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    per_customer_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    promotion: Mapped["Promotion"] = relationship(back_populates="coupons")
