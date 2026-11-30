"""Pydantic schemas for sales channels and channel-location mappings."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChannelCreateRequest(BaseModel):
    """Create a sales channel for a tenant."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=255)
    channel_type: Literal["online", "pos", "marketplace"]
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, v: str) -> str:
        return v.upper()


class ChannelUpdateRequest(BaseModel):
    """Update a sales channel."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=255)
    channel_type: Literal["online", "pos", "marketplace"] | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    is_active: bool | None = None

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, v: str | None) -> str | None:
        return v.upper() if v is not None else None


class ChannelLocationLinkRequest(BaseModel):
    """Link a sales channel to a fulfillment or store location."""

    model_config = ConfigDict(extra="forbid")

    location_id: uuid.UUID
    priority: int = Field(default=1, ge=1, le=100)


class ChannelLocationResponse(BaseModel):
    """Channel-to-location link details."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    channel_id: uuid.UUID
    location_id: uuid.UUID
    priority: int


class ChannelResponse(BaseModel):
    """Public sales channel representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    code: str
    name: str
    channel_type: str
    currency: str
    is_active: bool
    linked_location_ids: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
