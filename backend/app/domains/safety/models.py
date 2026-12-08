"""SQLAlchemy models for deterministic business safety invariants and findings."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from backend.app.domains.retailers.models import Retailer
    from backend.app.domains.risk.models import AppliedFix, RiskAssessment
    from backend.app.domains.simulation.models import Simulation


class BusinessInvariant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Deterministic business correctness rule evaluated against simulation state."""

    __tablename__ = "business_invariants"
    __table_args__ = (
        UniqueConstraint("retailer_id", "code", name="uq_business_invariants_code"),
        Index("ix_business_invariants_cat", "retailer_id", "category"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    rule_expression: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    retailer: Mapped["Retailer"] = relationship(back_populates="business_invariants")
    findings: Mapped[list["Finding"]] = relationship(back_populates="invariant")


class Finding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Confirmed deterministic invariant violation discovered during simulation."""

    __tablename__ = "findings"
    __table_args__ = (
        Index("ix_findings_sim_sev", "simulation_id", "severity"),
        Index("ix_findings_retailer_status", "retailer_id", "status"),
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
    invariant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_invariants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    actual_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    affected_entities: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    evidence_event_ids: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    ai_explanation: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)

    simulation: Mapped["Simulation"] = relationship(back_populates="findings")
    invariant: Mapped["BusinessInvariant"] = relationship(back_populates="findings")
    risk_assessments: Mapped[list["RiskAssessment"]] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )
    applied_fixes: Mapped[list["AppliedFix"]] = relationship(
        back_populates="finding", cascade="all, delete-orphan"
    )


class InvariantCheckResult(UUIDPrimaryKeyMixin, Base):
    """Persisted deterministic outcome for each of the four mandatory safety checks."""

    __tablename__ = "invariant_check_results"
    __table_args__ = (
        UniqueConstraint("simulation_id", "check_code", name="uq_inv_check_sim_code"),
        Index("ix_inv_check_sim_status", "simulation_id", "status"),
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
    invariant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_invariants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    check_code: Mapped[str] = mapped_column(String(64), nullable=False)
    invariant_code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    affected_transaction: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    actual_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    simulation: Mapped["Simulation"] = relationship(back_populates="check_results")
    invariant: Mapped["BusinessInvariant"] = relationship()
