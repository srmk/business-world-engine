"""Pydantic contracts for BI dashboard, 11-section reports, and PDF/CSV exports."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ReportCreateRequest(BaseModel):
    """Create an immutable verification report from stored SimulationRun evidence."""

    model_config = ConfigDict(extra="forbid")

    simulation_run_id: uuid.UUID
    title: str | None = Field(default=None, min_length=2, max_length=200)


class ReportExportRequest(BaseModel):
    """Export an existing report as PDF or CSV."""

    model_config = ConfigDict(extra="forbid")

    format: Literal["pdf", "csv"]


class ReportArtifactResponse(BaseModel):
    """Exported PDF/CSV artifact metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    report_id: uuid.UUID
    format: str
    filename: str
    content_type: str
    content_sha256: str
    byte_size: int
    created_at: datetime


class ReportSummaryResponse(BaseModel):
    """Summary metadata for a generated report."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    simulation_run_id: uuid.UUID
    readiness_assessment_id: uuid.UUID | None
    campaign_version_id: uuid.UUID
    snapshot_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    title: str
    report_hash: str
    created_at: datetime


class ReportDetailResponse(ReportSummaryResponse):
    """Complete 11-section report payload plus exported artifacts."""

    report_payload: dict[str, Any]
    artifacts: list[ReportArtifactResponse]


class DashboardCampaignHistoryItem(BaseModel):
    """Single campaign simulation entry in BI dashboard history."""

    simulation_run_id: uuid.UUID
    campaign_name: str
    campaign_version_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    status: str
    readiness_decision: str | None
    total_journeys: int
    completed_journeys: int
    failed_journeys: int
    transaction_count: int
    invariant_passed_count: int
    invariant_failed_count: int
    invariant_unverified_count: int
    created_at: datetime


class DashboardVersionTrendItem(BaseModel):
    """Version-over-version verification trend point."""

    campaign_version_id: uuid.UUID
    business_configuration_version_id: uuid.UUID
    run_count: int
    total_transactions: int
    total_failed_invariants: int
    open_findings: int
    latest_decision: str | None


class BIDashboardResponse(BaseModel):
    """Executive and operational business intelligence metrics derived strictly from DB."""

    tenant_id: uuid.UUID
    latest_readiness: dict[str, Any] | None
    total_runs: int
    total_journeys: int
    total_transactions: int
    succeeded_transactions: int
    rejected_transactions: int
    invariant_coverage: dict[str, int]
    findings_by_severity: dict[str, int]
    affected_channels: dict[str, int]
    affected_stores: dict[str, int]
    estimated_exposure: dict[str, Any]
    campaign_history: list[DashboardCampaignHistoryItem]
    version_trends: list[DashboardVersionTrendItem]
