"""Pydantic schemas for Integration Center sources, mappings, uploads, and sync runs."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from integrations.base.contracts import CanonicalDomain, SourceType

FORBIDDEN_CONFIG_KEYS = ("password", "secret", "token", "api_key", "private_key", "credential")


class IntegrationCreateRequest(BaseModel):
    """Register a data source integration for the active tenant."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=255)
    source_type: SourceType
    canonical_domain: CanonicalDomain
    config_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("config_metadata")
    @classmethod
    def reject_inline_secrets(cls, v: dict[str, Any]) -> dict[str, Any]:
        for key in v:
            lowered = key.lower()
            if any(marker in lowered for marker in FORBIDDEN_CONFIG_KEYS):
                raise ValueError(
                    f"Inline secret key '{key}' is not allowed in config_metadata; "
                    "use secret manager references."
                )
        return v


class IntegrationResponse(BaseModel):
    """Public integration connection representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    source_type: str
    canonical_domain: str
    status: str
    connection_health: str
    last_tested_at: datetime | None
    last_successful_sync_at: datetime | None
    config_metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ConnectionTestResponse(BaseModel):
    """Health check result for a connection."""

    connection_id: uuid.UUID
    ok: bool
    connection_health: str
    message: str
    checked_at: datetime


class FieldMappingUpsertRequest(BaseModel):
    """Versioned mapping rules from canonical target field -> source column name."""

    model_config = ConfigDict(extra="forbid")

    mapping_rules: dict[str, str] = Field(min_length=1)


class FieldMappingResponse(BaseModel):
    """Saved field mapping version."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    connection_id: uuid.UUID
    canonical_domain: str
    version: int
    schema_version: str
    mapping_rules: dict[str, str]
    is_active: bool
    created_at: datetime


class UploadPreviewResponse(BaseModel):
    """Schema discovery and bounded preview rows after file upload."""

    sync_run_id: uuid.UUID
    connection_id: uuid.UUID
    source_filename: str
    file_sha256: str
    total_rows: int
    detected_fields: list[dict[str, Any]]
    preview_rows: list[dict[str, Any]]
    suggested_mapping: dict[str, str]


class ImportExecuteRequest(BaseModel):
    """Execute import normalization and canonical persistence for an uploaded sync run."""

    model_config = ConfigDict(extra="forbid")

    sync_run_id: uuid.UUID


class SyncErrorResponse(BaseModel):
    """Row-level rejection record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    row_number: int
    field_name: str | None
    error_code: str
    message: str
    raw_excerpt: dict[str, Any]
    created_at: datetime


class SyncRunResponse(BaseModel):
    """Import sync run history summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    connection_id: uuid.UUID
    mapping_version: int | None
    schema_version: str
    status: str
    source_filename: str | None
    file_sha256: str | None
    total_rows: int
    processed_rows: int
    accepted_rows: int
    rejected_rows: int
    progress_percent: int
    source_cutoff_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class SyncRunDetailResponse(SyncRunResponse):
    """Sync run summary including preview and row-level rejection errors."""

    detected_fields: list[dict[str, Any]]
    preview_rows: list[dict[str, Any]]
    errors: list[SyncErrorResponse]
