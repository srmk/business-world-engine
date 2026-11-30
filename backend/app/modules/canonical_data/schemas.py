"""Pydantic schemas for canonical domain inspection, data quality, and snapshots."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CanonicalFieldSpecResponse(BaseModel):
    """Canonical field requirement specification."""

    name: str
    field_type: str
    required: bool
    description: str


class CanonicalDomainSchemaResponse(BaseModel):
    """Target field schema for a canonical retail domain."""

    domain: str
    schema_version: str
    fields: list[CanonicalFieldSpecResponse]


class TemporalWarningSchema(BaseModel):
    """Explicit temporal mismatch warning across canonical domains."""

    code: str
    severity: str
    message: str
    inventory_cutoff_at: datetime | None = None
    comparison_cutoff_at: datetime | None = None


class ReferentialIssueSchema(BaseModel):
    """Referential integrity anomaly detected across canonical entities."""

    code: str
    domain: str
    count: int
    message: str


class DataQualityReportResponse(BaseModel):
    """Separated connection health, freshness, completeness, integrity, and coverage report."""

    tenant_id: uuid.UUID
    connection_health_summary: dict[str, int]
    last_successful_sync_at: datetime | None
    data_freshness_hours: float | None
    required_field_completeness_pct: float
    record_rejection_rate_pct: float
    domain_coverage: dict[str, int]
    referential_integrity_issues: list[ReferentialIssueSchema]
    temporal_warnings: list[TemporalWarningSchema]


class SnapshotCreateRequest(BaseModel):
    """Request to freeze canonical data into an immutable Digital Twin snapshot."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=255)


class SnapshotResponse(BaseModel):
    """Immutable Digital Twin snapshot metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    status: str
    canonical_schema_version: str
    content_hash: str
    included_sync_run_ids: list[str]
    source_cutoff_at: datetime | None
    temporal_warnings: list[dict[str, Any]]
    data_quality_summary: dict[str, Any]
    domain_counts: dict[str, int]
    currency_assumptions: str
    timezone_assumptions: str
    created_by_user_id: uuid.UUID | None
    created_at: datetime


class CanonicalSummaryResponse(BaseModel):
    """Summary counts of normalized canonical records for the active tenant."""

    tenant_id: uuid.UUID
    domain_counts: dict[str, int]
    sample_skus: list[str]
