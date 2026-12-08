"""SQLAlchemy model for immutable final simulation verification reports."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from backend.app.domains.simulation.models import Simulation


class SimulationReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted final verification report combining invariants, risk, AI notes, & verdict."""

    __tablename__ = "simulation_reports"
    __table_args__ = (
        UniqueConstraint("simulation_id", name="uq_simulation_reports_sim_id"),
        CheckConstraint(
            "total_estimated_exposure_inr >= 0",
            name="ck_sim_reports_exposure_non_neg",
        ),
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
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("campaigns.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    simulation_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    verdict_label: Mapped[str] = mapped_column(String(32), nullable=False)
    verdict_reasons: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    policy_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="bwe-readiness-v1.0"
    )
    total_shoppers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_shoppers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_events: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_orders: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_returns: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_refunds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    channels_covered: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    invariant_results: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    findings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    critical_findings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    high_findings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_estimated_exposure_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    is_exposure_estimate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    executive_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    recommendations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    report_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    simulation: Mapped["Simulation"] = relationship(back_populates="report")
