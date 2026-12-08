"""SQLAlchemy models for deterministic financial risk assessments and applied fixes."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from backend.app.domains.promotions.models import CampaignRule
    from backend.app.domains.safety.models import Finding
    from backend.app.domains.simulation.models import Simulation


class RiskAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Deterministic financial exposure estimate and verdict recommendation."""

    __tablename__ = "risk_assessments"
    __table_args__ = (
        Index("ix_risk_assessments_sim_verdict", "simulation_id", "verdict_recommendation"),
        CheckConstraint("estimated_exposure_amount >= 0", name="ck_risk_exposure_non_neg"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    finding_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    estimated_exposure_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    is_estimate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    formula: Mapped[str] = mapped_column(String(255), nullable=False)
    assumptions: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    uncertainty_level: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    verdict_recommendation: Mapped[str] = mapped_column(
        String(32), nullable=False, default="REQUIRES REVIEW"
    )
    affected_transaction_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_affected_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    per_transaction_impact_inr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    estimated_campaign_volume: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overlap_deduction_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    calculation_breakdown: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    assumptions_config: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )

    simulation: Mapped["Simulation"] = relationship(back_populates="risk_assessments")
    finding: Mapped["Finding | None"] = relationship(back_populates="risk_assessments")


class AppliedFix(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Policy or rule remediation applied in response to a finding."""

    __tablename__ = "applied_fixes"
    __table_args__ = (
        Index("ix_applied_fixes_finding_status", "finding_id", "verification_status"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    finding_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    campaign_rule_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("campaign_rules.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    retest_simulation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    fix_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    patch_payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    applied_by: Mapped[str] = mapped_column(String(120), nullable=False, default="operator")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    applied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    finding: Mapped["Finding"] = relationship(back_populates="applied_fixes")
    campaign_rule: Mapped["CampaignRule | None"] = relationship(back_populates="applied_fixes")
    retest_simulation: Mapped["Simulation | None"] = relationship(
        back_populates="retest_fixes",
        foreign_keys=[retest_simulation_id],
    )
