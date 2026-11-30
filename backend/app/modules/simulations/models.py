"""SQLAlchemy models for simulation configurations, runs, actors, events, and checkpoints."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import (
    Base,
    JSONType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    utc_now,
)


class SimulationConfiguration(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Validated campaign execution setup pinning all immutable simulation inputs."""

    __tablename__ = "simulation_configurations"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    campaign_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("campaign_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("digital_twin_snapshots.id", ondelete="RESTRICT"),
        nullable=False,
    )
    business_configuration_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_configuration_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    channel_codes: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    location_codes: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    persona_ids: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    scenario_ids: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    journey_count: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    concurrency_level: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    max_total_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    max_duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    seed: Mapped[int] = mapped_column(Integer, nullable=False, default=42)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class SimulationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Stateful execution run tracking lifecycle, progress, retries, and findings."""

    __tablename__ = "simulation_runs"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_simulation_runs_tenant_idempotency"
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    simulation_configuration_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulation_configurations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    campaign_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("campaign_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("digital_twin_snapshots.id", ondelete="RESTRICT"),
        nullable=False,
    )
    business_configuration_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("business_configuration_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    twin_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_workspaces.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    audit_run_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("dt_audit_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", index=True)
    seed: Mapped[int] = mapped_column(Integer, nullable=False, default=42)
    concurrency_level: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    total_journeys: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active_journeys: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_journeys: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_journeys: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    transaction_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    succeeded_transactions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_transactions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invariant_passed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invariant_failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invariant_unverified_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    findings_by_severity: Mapped[dict[str, int]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    worker_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class SimulationActorInstance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Scheduled virtual journey unit inside a simulation run."""

    __tablename__ = "simulation_actor_instances"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    simulation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scenario_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("scenario_definitions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    persona_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_personas.id", ondelete="SET NULL"),
        nullable=True,
    )
    journey_index: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_key: Mapped[str] = mapped_column(String(120), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(32), nullable=False)
    location_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    steps_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SimulationEvent(UUIDPrimaryKeyMixin, Base):
    """Persisted lifecycle and monitoring timeline event for SSE streaming."""

    __tablename__ = "simulation_events"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    simulation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    correlation_id: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )


class SimulationCheckpoint(UUIDPrimaryKeyMixin, Base):
    """Persisted execution checkpoint enabling safe pause/resume and retry recovery."""

    __tablename__ = "simulation_checkpoints"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    simulation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    completed_journey_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    state_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    checkpoint_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
