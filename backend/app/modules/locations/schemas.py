"""Pydantic schemas for tenant business locations."""

import uuid
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator


def validate_timezone_name(value: str) -> str:
    """Validate an IANA timezone string."""
    cleaned = value.strip()
    try:
        ZoneInfo(cleaned)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown timezone: {cleaned}") from exc
    return cleaned


class LocationCreateRequest(BaseModel):
    """Create a store, warehouse, or fulfillment location."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=255)
    location_type: Literal["store", "warehouse", "fulfillment_center"]
    country: str = Field(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    timezone: str = Field(min_length=1, max_length=64)
    address_line1: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=120)

    @field_validator("country")
    @classmethod
    def uppercase_country(cls, v: str) -> str:
        return v.upper()

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, v: str) -> str:
        return validate_timezone_name(v)


class LocationUpdateRequest(BaseModel):
    """Update an existing business location."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=255)
    location_type: Literal["store", "warehouse", "fulfillment_center"] | None = None
    country: str | None = Field(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    address_line1: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None

    @field_validator("country")
    @classmethod
    def uppercase_country(cls, v: str | None) -> str | None:
        return v.upper() if v is not None else None

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, v: str | None) -> str | None:
        return validate_timezone_name(v) if v is not None else None


class LocationResponse(BaseModel):
    """Public location representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    code: str
    name: str
    location_type: str
    country: str
    timezone: str
    address_line1: str | None
    city: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
