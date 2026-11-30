"""Pydantic schemas for retailer business profile and onboarding status."""

import uuid
from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from backend.app.modules.locations.schemas import validate_timezone_name


class BusinessProfileUpsertRequest(BaseModel):
    """Create or update retailer business profile fields."""

    model_config = ConfigDict(extra="forbid")

    business_name: str = Field(min_length=2, max_length=255)
    industry: str = Field(min_length=2, max_length=120)
    country: str = Field(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    default_currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    timezone: str = Field(min_length=1, max_length=64)
    website: str | None = Field(default=None, max_length=500)
    administrator_user_id: uuid.UUID | None = None
    administrator_name: str | None = Field(default=None, min_length=2, max_length=255)
    administrator_email: EmailStr | None = None

    @field_validator("country", "default_currency")
    @classmethod
    def uppercase_iso(cls, v: str) -> str:
        return v.upper()

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, v: str) -> str:
        return validate_timezone_name(v)

    @field_validator("website")
    @classmethod
    def validate_website(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Website must be a valid http:// or https:// URL.")
        return cleaned


class BusinessProfileResponse(BaseModel):
    """Public retailer business profile."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    business_name: str
    industry: str
    country: str
    default_currency: str
    timezone: str
    website: str | None
    administrator_user_id: uuid.UUID | None
    administrator_name: str | None
    administrator_email: EmailStr | None
    onboarding_status: str
    onboarding_completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class OnboardingStepStatus(BaseModel):
    """Completion state for a single onboarding checklist step."""

    key: str
    title: str
    completed: bool
    detail: str


class OnboardingStatusResponse(BaseModel):
    """Overall retailer onboarding checklist and completion readiness."""

    tenant_id: uuid.UUID
    onboarding_status: str
    is_complete: bool
    dashboard_accessible: bool = True
    completed_steps: int
    total_steps: int
    steps: list[OnboardingStepStatus]
