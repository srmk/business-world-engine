"""SQLAlchemy model for persisted deterministic launch readiness assessments."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import (
    Base,
    JSONType,
    UUIDPrimaryKeyMixin,
    utc_now,
)


class ReadinessAssessment(UUIDPrimaryKeyMixin, Base):
    """Auditable, deterministic READY / BLOCKED / INCONCLUSIVE launch readiness decision."""

    __tablename__ = "readiness_assessments"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    simulation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("simulation_runs.id", ondelete="CASCADE"),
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
    decision: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    blocking_finding_ids: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    inconclusive_reasons: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    coverage_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    data_quality_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    financial_exposure_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    assessed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )
