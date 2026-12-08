"""SQLAlchemy models for simulation runs and trace events."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from backend.app.domains.agents.models import Shopper
    from backend.app.domains.orders.models import Order
    from backend.app.domains.promotions.models import Campaign
    from backend.app.domains.reporting.models import SimulationReport
    from backend.app.domains.retailers.models import Retailer
    from backend.app.domains.risk.models import AppliedFix, RiskAssessment
    from backend.app.domains.safety.models import Finding, InvariantCheckResult


class Simulation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Asynchronous simulation run evaluating a campaign against Digital Twin state."""

    __tablename__ = "simulations"
    __table_args__ = (Index("ix_simulations_retailer_status", "retailer_id", "status"),)

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("campaigns.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="CREATED")
    current_stage: Mapped[str] = mapped_column(String(64), nullable=False, default="CREATED")
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    concurrency_level: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=160)
    max_tool_calls_per_shopper: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    shopper_timeout_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=45.0)
    simulation_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="FIXED")
    seed: Mapped[int] = mapped_column(Integer, nullable=False, default=42)
    reset_sandbox_state: Mapped[bool] = mapped_column(nullable=False, default=False)
    inject_price_anomaly: Mapped[bool] = mapped_column(nullable=False, default=False)
    injected_anomaly_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    risk_assumptions: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    gemini_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="deterministic_fallback"
    )
    verdict: Mapped[str | None] = mapped_column(String(32), nullable=True)
    baseline_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    total_events: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    analyzing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    retailer: Mapped["Retailer"] = relationship(back_populates="simulations")
    campaign: Mapped["Campaign"] = relationship(back_populates="simulations")
    shoppers: Mapped[list["Shopper"]] = relationship(
        back_populates="simulation", cascade="all, delete-orphan"
    )
    sessions: Mapped[list["ShopperSessionRecord"]] = relationship(
        back_populates="simulation", cascade="all, delete-orphan"
    )
    events: Mapped[list["SimulationEvent"]] = relationship(
        back_populates="simulation", cascade="all, delete-orphan"
    )
    reasoning_logs: Mapped[list["AgentReasoningLog"]] = relationship(
        back_populates="simulation", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="simulation")
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="simulation", cascade="all, delete-orphan"
    )
    risk_assessments: Mapped[list["RiskAssessment"]] = relationship(
        back_populates="simulation", cascade="all, delete-orphan"
    )
    retest_fixes: Mapped[list["AppliedFix"]] = relationship(
        back_populates="retest_simulation",
        foreign_keys="AppliedFix.retest_simulation_id",
    )
    report: Mapped["SimulationReport | None"] = relationship(
        back_populates="simulation",
        uselist=False,
        cascade="all, delete-orphan",
    )
    check_results: Mapped[list["InvariantCheckResult"]] = relationship(
        back_populates="simulation",
        cascade="all, delete-orphan",
    )


class SimulationEvent(UUIDPrimaryKeyMixin, Base):
    """Immutable command/action trace event recorded during simulation execution."""

    __tablename__ = "simulation_events"
    __table_args__ = (
        Index("ix_simulation_events_sim_seq", "simulation_id", "sequence_num"),
        Index("ix_simulation_events_corr", "correlation_id"),
    )

    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    shopper_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shoppers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("stores.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    sequence_num: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(32), nullable=False)
    command_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    state_before: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    state_after: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    correlation_id: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )

    simulation: Mapped["Simulation"] = relationship(back_populates="events")
    shopper: Mapped["Shopper | None"] = relationship(back_populates="events")


class ShopperSessionRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-shopper runtime execution state isolated per simulation run."""

    __tablename__ = "shopper_sessions"
    __table_args__ = (
        Index("ix_shopper_sessions_sim_status", "simulation_id", "status"),
    )

    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    shopper_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shoppers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    persona_type: Mapped[str] = mapped_column(String(64), nullable=False)
    active_channel: Mapped[str] = mapped_column(String(32), nullable=False, default="ecommerce")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    tool_calls_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    goal_completed: Mapped[bool] = mapped_column(nullable=False, default=False)
    completion_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    session_state: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    simulation: Mapped["Simulation"] = relationship(back_populates="sessions")


class AgentReasoningLog(UUIDPrimaryKeyMixin, Base):
    """Private AI reasoning & model telemetry log kept separate from public event feeds."""

    __tablename__ = "agent_reasoning_logs"
    __table_args__ = (
        Index("ix_reasoning_sim_session_step", "simulation_id", "session_id", "step_num"),
    )

    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shopper_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retailers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    shopper_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("shoppers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_num: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    selected_tool: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reasoning_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tool_arguments: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    tool_succeeded: Mapped[bool] = mapped_column(nullable=False, default=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    candidates_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    correlation_id: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    simulation: Mapped["Simulation"] = relationship(back_populates="reasoning_logs")
