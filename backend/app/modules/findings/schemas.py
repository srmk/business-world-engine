"""Pydantic contracts for Findings, Evidence Timelines, AI Root-Cause, and Retests."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class FindingHistoryResponse(BaseModel):
    """Audit trail entry for a finding."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    finding_id: uuid.UUID
    simulation_run_id: uuid.UUID | None
    audit_run_id: uuid.UUID | None
    event_type: str
    previous_status: str | None
    new_status: str | None
    note: str | None
    actor_user_id: uuid.UUID | None
    details: dict[str, Any]
    created_at: datetime


class FindingTraceEvidenceResponse(BaseModel):
    """Digital Twin trace event referenced by a finding."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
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
    created_at: datetime


class FindingSummaryResponse(BaseModel):
    """Finding summary for list and filter views."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    audit_run_id: uuid.UUID
    twin_id: uuid.UUID
    simulation_run_id: uuid.UUID | None
    campaign_version_id: uuid.UUID | None
    invariant_id: str
    category: str
    severity: str
    finding_status: str
    novelty_label: str
    fingerprint: str | None
    title: str
    description: str
    expected_result: str
    actual_result: str
    affected_entities: list[dict[str, Any]]
    evidence_trace_ids: list[str]
    reproduction_details: dict[str, Any]
    business_configuration_version_id: uuid.UUID
    snapshot_id: uuid.UUID
    financial_exposure: dict[str, Any] | None
    ai_explanation: dict[str, Any] | None
    resolution_note: str | None
    resolved_at: datetime | None
    created_at: datetime


class FindingDetailResponse(FindingSummaryResponse):
    """Complete finding record with evidence trace timeline and retest/resolution history."""

    evidence_timeline: list[FindingTraceEvidenceResponse]
    history: list[FindingHistoryResponse]


class FindingStatusUpdateRequest(BaseModel):
    """Update a finding's triage/resolution status."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["open", "acknowledged", "resolved", "dismissed"]
    note: str = Field(min_length=2, max_length=500)


class FindingExplainRequest(BaseModel):
    """Request AI-assisted root-cause explanation on verified finding evidence."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["deterministic_fixture", "ai_claude"] = "deterministic_fixture"


class FindingRetestRequest(BaseModel):
    """Retest a finding in a fresh isolated Digital Twin without modifying original runs."""

    model_config = ConfigDict(extra="forbid")

    business_configuration_version_id: uuid.UUID | None = None
    snapshot_id: uuid.UUID | None = None
    resolve_on_pass: bool = True


class FindingRetestResponse(BaseModel):
    """Result of executing an isolated retest for a finding."""

    finding_id: uuid.UUID
    retest_twin_id: uuid.UUID
    retest_audit_run_id: uuid.UUID
    invariant_id: str
    retest_status: str
    passed: bool
    finding_status: str
    history_entry: FindingHistoryResponse
