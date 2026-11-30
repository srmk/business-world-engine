"""Pydantic schemas for campaigns and versioned campaign definitions."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _normalize_code_list(values: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in values:
        code = raw.strip().upper()
        if code and code not in seen:
            seen.add(code)
            cleaned.append(code)
    return cleaned


class CampaignVersionPayloadBase(BaseModel):
    """Shared campaign version fields."""

    model_config = ConfigDict(extra="forbid")

    business_configuration_version_id: uuid.UUID
    target_channel_codes: list[str] = Field(default_factory=list)
    target_location_codes: list[str] = Field(default_factory=list)
    promotion_codes: list[str] = Field(default_factory=list)
    coupon_codes: list[str] = Field(default_factory=list)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    change_reason: str = Field(min_length=3, max_length=500)

    @field_validator(
        "target_channel_codes",
        "target_location_codes",
        "promotion_codes",
        "coupon_codes",
    )
    @classmethod
    def clean_codes(cls, v: list[str]) -> list[str]:
        return _normalize_code_list(v)

    @model_validator(mode="after")
    def check_time_window(self) -> "CampaignVersionPayloadBase":
        if (
            self.starts_at is not None
            and self.ends_at is not None
            and self.ends_at <= self.starts_at
        ):
            raise ValueError("ends_at must be later than starts_at.")
        return self


class CampaignCreateRequest(CampaignVersionPayloadBase):
    """Create a campaign with an initial draft version pinned to a config version."""

    name: str = Field(min_length=2, max_length=255)
    description: str = Field(default="", max_length=500)


class CampaignVersionCreateRequest(CampaignVersionPayloadBase):
    """Create a new draft campaign version."""


class CampaignVersionUpdateRequest(CampaignVersionPayloadBase):
    """Update a mutable draft campaign version."""


class CampaignPublishRequest(BaseModel):
    """Publish a campaign version as immutable."""

    model_config = ConfigDict(extra="forbid")

    change_reason: str | None = Field(default=None, min_length=3, max_length=500)


class CampaignVersionResponse(BaseModel):
    """Public campaign version record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    campaign_id: uuid.UUID
    version_number: int
    status: str
    business_configuration_version_id: uuid.UUID
    target_channel_codes: list[str]
    target_location_codes: list[str]
    promotion_codes: list[str]
    coupon_codes: list[str]
    starts_at: datetime | None
    ends_at: datetime | None
    change_reason: str
    content_hash: str
    created_by_user_id: uuid.UUID | None
    updated_by_user_id: uuid.UUID | None
    published_by_user_id: uuid.UUID | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CampaignResponse(BaseModel):
    """Campaign header summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    description: str
    active_published_version_id: uuid.UUID | None
    created_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class CampaignDetailResponse(CampaignResponse):
    """Campaign header with full version history."""

    versions: list[CampaignVersionResponse]
