"""Pydantic request and response contracts for Simulation Orchestration & Monitoring."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SimulationCreateRequest(BaseModel):
    """Campaign simulation configuration and run launch request."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    campaign_version_id: uuid.UUID
    snapshot_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    channel_codes: list[str] = Field(min_length=1, max_length=20)
    location_codes: list[str] = Field(min_length=1, max_length=50)
    persona_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)
    scenario_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)
    journey_count: int = Field(default=4, ge=1, le=50)
    concurrency_level: int = Field(default=2, ge=1, le=20)
    max_total_steps: int = Field(default=200, ge=1, le=500)
    max_duration_seconds: int = Field(default=300, ge=10, le=600)
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    max_retries: int = Field(default=2, ge=0, le=5)
    idempotency_key: str | None = Field(default=None, max_length=120)
    auto_start: bool = False

    @field_validator("channel_codes", "location_codes")
    @classmethod
    def normalize_codes(cls, items: list[str]) -> list[str]:
        cleaned = [item.strip().upper() for item in items if item.strip()]
        if not cleaned:
            raise ValueError("Code list cannot be empty.")
        return list(dict.fromkeys(cleaned))


class SimulationConfigurationResponse(BaseModel):
    """Persisted simulation campaign configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    campaign_version_id: uuid.UUID
    snapshot_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    channel_codes: list[str]
    location_codes: list[str]
    persona_ids: list[str]
    scenario_ids: list[str]
    journey_count: int
    concurrency_level: int
    max_total_steps: int
    max_duration_seconds: int
    seed: int
    created_at: datetime


class SimulationActorInstanceResponse(BaseModel):
    """Scheduled virtual journey execution record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scenario_id: uuid.UUID
    persona_id: uuid.UUID | None
    journey_index: int
    actor_key: str
    channel_type: str
    location_code: str | None
    status: str
    steps_completed: int
    total_steps: int
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None


class SimulationEventResponse(BaseModel):
    """Persisted timeline event for simulation monitoring."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    simulation_run_id: uuid.UUID
    event_type: str
    status: str
    message: str
    payload: dict[str, Any]
    correlation_id: str
    created_at: datetime


class SimulationRunResponse(BaseModel):
    """Simulation run status, progress, invariant counts, and worker metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    simulation_configuration_id: uuid.UUID
    campaign_version_id: uuid.UUID
    snapshot_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    twin_id: uuid.UUID | None
    audit_run_id: uuid.UUID | None
    status: str
    seed: int
    concurrency_level: int
    total_journeys: int
    active_journeys: int
    completed_journeys: int
    failed_journeys: int
    transaction_count: int
    succeeded_transactions: int
    rejected_transactions: int
    invariant_passed_count: int
    invariant_failed_count: int
    invariant_unverified_count: int
    findings_by_severity: dict[str, int]
    worker_id: str | None
    retry_count: int
    max_retries: int
    last_error: str | None
    idempotency_key: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SimulationRunDetailResponse(SimulationRunResponse):
    """Detailed simulation run including configuration, actors, and timeline events."""

    configuration: SimulationConfigurationResponse
    actors: list[SimulationActorInstanceResponse]
    events: list[SimulationEventResponse]
