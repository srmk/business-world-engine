"""Pydantic request and response schemas for autonomous shopper simulation runs."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.app.domains.risk.service import ExposureAssumptionsConfig
from backend.app.domains.simulation.modes import SimulationMode


class CreateSimulationRequest(BaseModel):
    """Create a simulation run targeting a campaign and simulation posture."""

    model_config = ConfigDict(extra="forbid")

    campaign_id: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, max_length=255)
    simulation_mode: SimulationMode = SimulationMode.FIXED
    concurrency_level: int = Field(default=5, ge=1, le=20)
    max_tool_calls_per_shopper: int = Field(default=8, ge=1, le=30)
    shopper_timeout_seconds: float = Field(default=45.0, gt=0.05, le=300.0)
    seed: int = Field(default=42)
    shopper_count: int = Field(default=20, ge=1, le=20)
    reset_sandbox_state: bool = False
    inject_price_anomaly: bool = False
    injected_anomaly_price: Decimal | None = Field(default=None, gt=Decimal("0.00"))
    risk_assumptions: ExposureAssumptionsConfig | None = None


class RunSimulationRequest(BaseModel):
    """Control whether simulation runs synchronously for request or asynchronously in background."""

    model_config = ConfigDict(extra="forbid")

    execute_in_background: bool = False


class StartSimulationRequest(CreateSimulationRequest):
    """Create and immediately start a simulation run in one API call."""

    execute_in_background: bool = False


class SimulationReviewValidationRequest(BaseModel):
    """Select the saved campaign to validate before a simulation can be launched."""

    model_config = ConfigDict(extra="forbid")

    campaign_id: str = Field(min_length=1, max_length=64)


class ReviewedSimulationLaunchRequest(StartSimulationRequest):
    """Launch request that requires a saved campaign and validated review configuration."""

    campaign_id: str = Field(min_length=1, max_length=64)


class SimulationReviewValidationResponse(BaseModel):
    """Structural readiness of saved simulation inputs, not safety-check outcomes."""

    retailer_name: str
    campaign_id: str | None = None
    campaign_name: str | None = None
    configuration_valid: bool
    errors: list[str] = Field(default_factory=list)
    product_count: int
    expected_shopper_count: int | None = None
    active_shopper_count: int = 0
    persona_counts: dict[str, int] = Field(default_factory=dict)
    channel_distribution: dict[str, int] = Field(default_factory=dict)
    checked_at: datetime


class ShopperSessionResponse(BaseModel):
    """Distinct shopper runtime session summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    simulation_id: uuid.UUID
    shopper_id: uuid.UUID
    customer_id: str
    persona_type: str
    active_channel: str
    status: str
    tool_calls_count: int
    goal_completed: bool
    completion_summary: str
    error_count: int
    last_error: str | None
    session_state: dict[str, Any]
    started_at: datetime | None
    completed_at: datetime | None


class ShopperActivityResponse(ShopperSessionResponse):
    """Enriched shopper activity view for monitoring and dashboard inspection."""

    display_name: str = ""
    shopping_objective: str = ""


class SimulationSummaryResponse(BaseModel):
    """Simulation run status and distinct shopper session cohort."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    campaign_id: uuid.UUID
    name: str
    status: str
    current_stage: str = "CREATED"
    progress_pct: int = 0
    simulation_mode: str
    concurrency_level: int
    max_steps: int
    max_tool_calls_per_shopper: int
    shopper_timeout_seconds: float
    seed: int
    reset_sandbox_state: bool = False
    inject_price_anomaly: bool = False
    gemini_mode: str
    verdict: str | None = None
    total_events: int
    error_message: str | None
    started_at: datetime | None
    analyzing_at: datetime | None = None
    completed_at: datetime | None
    created_at: datetime
    sessions: list[ShopperSessionResponse] = Field(default_factory=list)


class SimulationStatusResponse(BaseModel):
    """Focused simulation lifecycle status summary for live polling dashboards."""

    id: uuid.UUID
    name: str
    campaign_id: uuid.UUID
    campaign_name: str | None = None
    status: str
    current_stage: str
    progress_pct: int
    simulation_mode: str
    seed: int
    verdict: str | None = None
    total_events: int
    error_message: str | None = None
    shopper_status_counts: dict[str, int] = Field(default_factory=dict)
    created_at: datetime
    started_at: datetime | None = None
    analyzing_at: datetime | None = None
    completed_at: datetime | None = None


class InvariantCheckResultResponse(BaseModel):
    """Persisted deterministic record for each of the four mandatory checks."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID | None = None
    simulation_id: uuid.UUID
    invariant_id: uuid.UUID
    check_code: str
    invariant_code: str
    name: str
    status: str
    severity: str
    affected_transaction: dict[str, Any] | None
    evidence: dict[str, Any]
    expected_behavior: str
    actual_behavior: str
    evaluated_at: datetime


class FindingResponse(BaseModel):
    """Verified deterministic business invariant violation and attached AI explanation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    simulation_id: uuid.UUID
    invariant_id: uuid.UUID
    invariant_code: str
    severity: str
    status: str
    title: str
    description: str
    expected_behavior: str
    actual_behavior: str
    affected_entities: list[dict[str, Any]]
    evidence_event_ids: list[str]
    ai_explanation: dict[str, Any] | None = None
    created_at: datetime


class VerdictResponse(BaseModel):
    """Structured deterministic launch verdict returned by the verdict engine."""

    simulation_id: uuid.UUID
    final_verdict: str
    total_findings: int
    critical_findings: int
    passed_checks: list[str]
    failed_checks: list[str]
    warning_checks: list[str] = Field(default_factory=list)
    not_evaluated_checks: list[str] = Field(default_factory=list)
    estimated_financial_exposure: str
    currency: str = "INR"
    is_estimate: bool = True
    risk_assumptions: list[str] = Field(default_factory=list)
    verdict_reasons: list[str] = Field(default_factory=list)
    policy_version: str


class RiskBreakdownResponse(BaseModel):
    """Configurable financial exposure estimate and overlap-deduplicated calculation breakdown."""

    simulation_id: uuid.UUID
    currency: str
    total_estimated_exposure_inr: str
    total_overlap_deduction_inr: str
    is_estimate: bool = True
    verdict_recommendation: str
    assumptions_config: dict[str, Any]
    risk_assumptions: list[str]
    calculation_breakdown: list[dict[str, Any]]


class SimulationResultsResponse(BaseModel):
    """Complete persisted simulation results, deterministic verdict, exposure, & AI report."""

    id: uuid.UUID
    simulation_id: uuid.UUID
    campaign_id: uuid.UUID
    simulation_mode: str
    seed: int
    verdict: str
    final_verdict: str
    verdict_label: str
    verdict_reasons: list[str]
    policy_version: str
    total_shoppers: int
    completed_shoppers: int
    total_events: int
    total_orders: int
    total_returns: int
    total_refunds: int
    channels_covered: list[str]
    passed_checks: list[str] = Field(default_factory=list)
    failed_checks: list[str] = Field(default_factory=list)
    critical_findings_count: int
    high_findings_count: int
    findings_count: int
    invariant_results: list[dict[str, Any]]
    total_estimated_exposure_inr: str
    estimated_financial_exposure: str
    is_exposure_estimate: bool
    risk_assumptions: list[str] = Field(default_factory=list)
    calculation_breakdown: list[dict[str, Any]] = Field(default_factory=list)
    executive_summary: dict[str, Any]
    recommendations: list[dict[str, Any]]
    report_payload: dict[str, Any]
    findings: list[FindingResponse] = Field(default_factory=list)
    generated_at: datetime


class PublicSimulationEventResponse(BaseModel):
    """Sanitized public event feed entry (never includes internal AI reasoning traces)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    simulation_id: uuid.UUID
    shopper_id: uuid.UUID | None
    store_id: uuid.UUID | None
    sequence_num: int
    event_type: str
    channel_type: str
    command_name: str
    status: str
    payload: dict[str, Any]
    state_before: dict[str, Any]
    state_after: dict[str, Any]
    correlation_id: str
    created_at: datetime


class PrivateAgentReasoningResponse(BaseModel):
    """Private internal AI reasoning & token trace kept separate from the public feed."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    simulation_id: uuid.UUID
    session_id: uuid.UUID
    shopper_id: uuid.UUID
    step_num: int
    provider: str
    model: str
    selected_tool: str | None
    reasoning_text: str
    tool_arguments: dict[str, Any]
    tool_succeeded: bool
    prompt_tokens: int
    candidates_tokens: int
    latency_ms: float
    correlation_id: str
    created_at: datetime
