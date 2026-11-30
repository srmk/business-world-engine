"""Pydantic schemas for Persona Studio API endpoints."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ai.schemas.persona import PersonaCategory, PersonaPayload


class PersonaCategoryInfo(BaseModel):
    """Metadata describing a supported customer persona category."""

    category: PersonaCategory
    description: str


class PersonaCreateRequest(BaseModel):
    """Create a customer persona manually."""

    model_config = ConfigDict(extra="forbid")

    persona: PersonaPayload
    is_selected: bool = True


class PersonaUpdateRequest(BaseModel):
    """Create a new approved version for an existing customer persona."""

    model_config = ConfigDict(extra="forbid")

    persona: PersonaPayload
    is_selected: bool | None = None


class PersonaSelectionRequest(BaseModel):
    """Toggle persona inclusion in upcoming simulation runs."""

    model_config = ConfigDict(extra="forbid")

    is_selected: bool


class PersonaGenerateRequest(BaseModel):
    """Generate structured behavioral personas via deterministic fixture or AI provider."""

    model_config = ConfigDict(extra="forbid")

    categories: list[PersonaCategory] = Field(min_length=1, max_length=9)
    count: int = Field(ge=1, le=10)
    mode: Literal["deterministic_fixture", "ai_claude"] = "deterministic_fixture"
    seed: int | None = Field(default=42, ge=0, le=2_147_483_647)
    retailer_context: str = Field(default="", max_length=400)
    save_to_library: bool = True


class PersonaVersionResponse(BaseModel):
    """Versioned persona snapshot including AI generation provenance."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    persona_id: uuid.UUID
    version_number: int
    status: str
    persona_payload: dict[str, Any]
    provider: str
    model_name: str | None
    prompt_version: str | None
    generation_seed: int | None
    content_hash: str
    created_by_user_id: uuid.UUID | None
    created_at: datetime


class PersonaResponse(BaseModel):
    """Saved persona summary with its active version payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    category: str
    source_type: str
    is_selected: bool
    active_version_id: uuid.UUID | None
    active_version: PersonaVersionResponse | None = None
    created_at: datetime
    updated_at: datetime


class PersonaDetailResponse(PersonaResponse):
    """Saved persona including full version history."""

    versions: list[PersonaVersionResponse]


class PersonaGenerateResponse(BaseModel):
    """Result of persona generation (previewed and/or persisted)."""

    provider: str
    model_name: str
    prompt_version: str
    generation_seed: int | None
    saved_to_library: bool
    generated_personas: list[PersonaPayload]
    saved_records: list[PersonaResponse] = Field(default_factory=list)
