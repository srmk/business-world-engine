"""Pydantic schemas for Scenario Engine API endpoints."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ai.schemas.scenario import ScenarioCategory, ScenarioPayload, ScenarioValidationReport


class ScenarioTemplateResponse(BaseModel):
    """Curated scenario template metadata and payload."""

    category: ScenarioCategory
    description: str
    template: ScenarioPayload


class ScenarioCreateRequest(BaseModel):
    """Create a scenario manually or from a template."""

    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioPayload
    source_type: Literal["manual", "template"] = "manual"
    business_configuration_version_id: uuid.UUID | None = None
    snapshot_id: uuid.UUID | None = None
    is_enabled: bool = True


class ScenarioUpdateRequest(BaseModel):
    """Create a new scenario version after running validation."""

    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioPayload
    business_configuration_version_id: uuid.UUID | None = None
    snapshot_id: uuid.UUID | None = None
    is_enabled: bool | None = None


class ScenarioValidateRequest(BaseModel):
    """Validate an existing scenario against a configuration version and snapshot."""

    model_config = ConfigDict(extra="forbid")

    business_configuration_version_id: uuid.UUID | None = None
    snapshot_id: uuid.UUID | None = None
    require_snapshot_data: bool = False


class ScenarioEnableRequest(BaseModel):
    """Enable or disable a scenario in the tenant's reusable library."""

    model_config = ConfigDict(extra="forbid")

    is_enabled: bool


class ScenarioGenerateRequest(BaseModel):
    """Generate structured omnichannel scenarios via deterministic fixture or AI provider."""

    model_config = ConfigDict(extra="forbid")

    categories: list[ScenarioCategory] = Field(min_length=1, max_length=7)
    count: int = Field(ge=1, le=7)
    mode: Literal["deterministic_fixture", "ai_claude"] = "deterministic_fixture"
    seed: int | None = Field(default=42, ge=0, le=2_147_483_647)
    retailer_context: str = Field(default="", max_length=400)
    business_configuration_version_id: uuid.UUID | None = None
    snapshot_id: uuid.UUID | None = None
    save_to_library: bool = True


class ScenarioVersionResponse(BaseModel):
    """Versioned scenario definition with 6-gate validation report."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    scenario_id: uuid.UUID
    version_number: int
    status: str
    scenario_payload: dict[str, Any]
    validation_report: dict[str, Any]
    business_configuration_version_id: uuid.UUID | None
    snapshot_id: uuid.UUID | None
    provider: str
    model_name: str | None
    prompt_version: str | None
    generation_seed: int | None
    content_hash: str
    created_by_user_id: uuid.UUID | None
    created_at: datetime


class ScenarioResponse(BaseModel):
    """Scenario library summary including active version."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    category: str
    source_type: str
    is_enabled: bool
    active_version_id: uuid.UUID | None
    active_version: ScenarioVersionResponse | None = None
    created_at: datetime
    updated_at: datetime


class ScenarioDetailResponse(ScenarioResponse):
    """Scenario details with full version history."""

    versions: list[ScenarioVersionResponse]


class ScenarioGenerateResponse(BaseModel):
    """Batch scenario generation response with validation reports."""

    provider: str
    model_name: str
    prompt_version: str
    generation_seed: int | None
    saved_to_library: bool
    generated_scenarios: list[ScenarioPayload]
    validation_reports: list[ScenarioValidationReport]
    saved_records: list[ScenarioResponse] = Field(default_factory=list)
