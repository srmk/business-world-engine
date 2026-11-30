"""Pydantic contracts for deterministic launch readiness assessment."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

ReadinessDecision = Literal["READY", "BLOCKED", "INCONCLUSIVE"]


class ReadinessEvaluateRequest(BaseModel):
    """Evaluate launch readiness deterministically from a SimulationRun."""

    model_config = ConfigDict(extra="forbid")

    simulation_run_id: uuid.UUID


class ReadinessAssessmentResponse(BaseModel):
    """Persisted auditable READY / BLOCKED / INCONCLUSIVE decision."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    simulation_run_id: uuid.UUID
    campaign_version_id: uuid.UUID
    snapshot_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    decision: ReadinessDecision
    policy_version: str
    blocking_finding_ids: list[str]
    inconclusive_reasons: list[str]
    coverage_summary: dict[str, Any]
    data_quality_summary: dict[str, Any]
    financial_exposure_summary: dict[str, Any]
    assessed_by_user_id: uuid.UUID | None
    assessed_at: datetime
