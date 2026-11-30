"""Pydantic contracts for Digital Twin workspace lifecycle, commands, and traces."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from simulation.commands.schemas import CommandExecutionResult, CommandRequest


class TwinCreateRequest(BaseModel):
    """Hydrate an isolated Digital Twin from an immutable snapshot and published policy."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=200)
    snapshot_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    campaign_version_id: uuid.UUID | None = None
    seed: int = Field(default=42, ge=0, le=2_147_483_647)


class TwinWorkspaceResponse(BaseModel):
    """Digital Twin summary metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    status: str
    snapshot_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    campaign_version_id: uuid.UUID | None
    currency: str
    seed: int
    baseline_hash: str
    current_state_hash: str | None = None
    created_at: datetime
    updated_at: datetime


class TwinInventoryResponse(BaseModel):
    """Inventory position inside a Digital Twin."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku: str
    location_code: str
    on_hand: int
    reserved: int
    allocated: int
    safety_stock: int
    version: int


class TwinOrderResponse(BaseModel):
    """Simulated order inside a Digital Twin."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_key: str
    channel_code: str
    location_code: str
    currency: str
    subtotal: Decimal
    discount_total: Decimal
    loyalty_discount_total: Decimal
    total: Decimal
    refunded_total: Decimal
    points_earned: int
    points_redeemed: int
    applied_promotions: list[str]
    applied_coupons: list[str]
    status: str
    created_at: datetime


class TwinTraceEventResponse(BaseModel):
    """Immutable command/transaction trace inside a Digital Twin."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    twin_id: uuid.UUID
    run_id: uuid.UUID | None
    scenario_id: uuid.UUID | None
    actor_key: str
    channel_code: str
    command_name: str
    validated_inputs: dict[str, Any]
    state_before: dict[str, Any]
    state_after: dict[str, Any]
    result_status: str
    error_code: str | None
    error_message: str | None
    correlation_id: str
    causation_id: str | None
    entity_refs: dict[str, Any]
    idempotency_key: str | None
    created_at: datetime


class ExecuteCommandRequest(CommandRequest):
    """Single allowlisted command execution inside a Digital Twin."""


class ExecuteScenarioRequest(BaseModel):
    """Execute a validated ScenarioDefinition's active version inside a Digital Twin."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: uuid.UUID
    reset_before_run: bool = False


class ActorExecutionSummaryResponse(BaseModel):
    """Per-actor execution summary."""

    actor_key: str
    channel_type: str
    step_results: list[CommandExecutionResult]


class ExecuteScenarioResponse(BaseModel):
    """Summary returned after running a scenario's virtual actors in a Digital Twin."""

    run_id: uuid.UUID
    twin_id: uuid.UUID
    scenario_name: str
    concurrent_mode: bool
    total_commands: int
    succeeded_commands: int
    rejected_commands: int
    replayed_commands: int
    final_state_hash: str
    actor_summaries: list[ActorExecutionSummaryResponse]


class InvariantResultResponse(BaseModel):
    """Persisted deterministic evaluation for a single invariant."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invariant_id: str
    category: str
    status: str
    severity: str
    expected: str
    actual: str
    policy_version: str
    entity_references: list[dict[str, Any]]
    evidence_references: list[str]
    evaluated_at: datetime


class SimulationFindingResponse(BaseModel):
    """Persisted finding emitted from a failed deterministic invariant."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    invariant_result_id: uuid.UUID
    invariant_id: str
    category: str
    severity: str
    finding_status: str
    title: str
    description: str
    expected_result: str
    actual_result: str
    affected_entities: list[dict[str, Any]]
    evidence_trace_ids: list[str]
    reproduction_details: dict[str, Any]
    business_configuration_version_id: uuid.UUID
    snapshot_id: uuid.UUID
    created_at: datetime


class AuditRunSummaryResponse(BaseModel):
    """Summary metadata for a deterministic invariant audit run."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    twin_id: uuid.UUID
    snapshot_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    policy_version_label: str
    overall_status: str
    total_invariants: int
    passed_count: int
    failed_count: int
    unverified_count: int
    not_applicable_count: int
    error_count: int
    audited_at: datetime


class AuditRunDetailResponse(AuditRunSummaryResponse):
    """Complete deterministic audit run with all invariant results and findings."""

    invariant_results: list[InvariantResultResponse]
    findings: list[SimulationFindingResponse]
