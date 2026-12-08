"""Strict Pydantic schemas for plain-English campaign parsing, storage, and management."""

import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from backend.app.schemas.catalog import CampaignRuleSummary

CampaignStatus = Literal["draft", "active", "paused", "archived"]
CampaignDiscountType = Literal["percentage", "fixed_amount"]

_UNSAFE_CODE_RE = re.compile(
    r"(?:__import__|eval\s*\(|exec\s*\(|<\s*script|;\s*drop\s+table|\bsubprocess\b)",
    re.IGNORECASE,
)


def _serialize_decimal_number(value: Decimal | None) -> int | float | None:
    if value is None:
        return None
    if value == value.to_integral_value():
        return int(value)
    return float(value)


class StructuredCampaignConfig(BaseModel):
    """Strict Pydantic-validated structured configuration extracted from a campaign brief."""

    model_config = ConfigDict(extra="forbid")

    campaign_name: str = Field(..., min_length=1, max_length=255)
    discount_type: CampaignDiscountType = "percentage"
    discount_value: Decimal = Field(..., ge=Decimal("0"))
    eligible_categories: list[str] = Field(default_factory=list)
    allow_loyalty_coupon: bool = True
    loyalty_points_enabled: bool = True
    currency: str = Field(default="INR", min_length=3, max_length=10)
    minimum_margin_percent: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("100")
    )
    inventory_validation: bool = True
    price_validation: bool = True
    refund_points_reversal: bool = True

    @field_validator("campaign_name")
    @classmethod
    def validate_campaign_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("campaign_name must not be empty.")
        if _UNSAFE_CODE_RE.search(cleaned):
            raise ValueError("campaign_name contains disallowed script/instruction content.")
        return cleaned

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned.isalpha():
            raise ValueError("currency must be an alphabetic ISO currency code.")
        return cleaned

    @field_validator("eligible_categories")
    @classmethod
    def clean_categories(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for raw in value:
            cleaned = raw.strip()
            if not cleaned:
                continue
            if _UNSAFE_CODE_RE.search(cleaned):
                raise ValueError("eligible_categories contains disallowed content.")
            key = cleaned.lower()
            if key not in seen:
                seen.add(key)
                result.append(cleaned)
        return result

    @model_validator(mode="after")
    def validate_discount_bounds(self) -> "StructuredCampaignConfig":
        if self.discount_type == "percentage" and self.discount_value > Decimal("100"):
            raise ValueError("Percentage discount_value cannot exceed 100.")
        return self

    @field_serializer("discount_value", when_used="json")
    def serialize_discount_value(self, value: Decimal) -> int | float:
        serialized = _serialize_decimal_number(value)
        assert serialized is not None
        return serialized

    @field_serializer("minimum_margin_percent", when_used="json")
    def serialize_min_margin(self, value: Decimal | None) -> int | float | None:
        return _serialize_decimal_number(value)


class CampaignParseInput(BaseModel):
    """Input passed to a CampaignParserInterface implementation."""

    model_config = ConfigDict(extra="forbid")

    campaign_name: str | None = Field(default=None, max_length=255)
    description: str = Field(..., min_length=3, max_length=4000)
    currency: str = Field(default="INR", min_length=3, max_length=10)


class CampaignParseOutcome(BaseModel):
    """Validated parse result from a campaign parser implementation."""

    model_config = ConfigDict(extra="forbid")

    config: StructuredCampaignConfig
    parser_provider: str
    warnings: list[str] = Field(default_factory=list)


class CampaignCreateRequest(BaseModel):
    """Create a retail campaign from a plain-English description and optional overrides."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=3, max_length=4000)
    code: str | None = Field(default=None, min_length=2, max_length=64)
    campaign_type: str = Field(default="promotional", min_length=2, max_length=64)
    status: CampaignStatus = "draft"
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    structured_config: StructuredCampaignConfig | None = None


class CampaignUpdateRequest(BaseModel):
    """Edit campaign details, plain-English brief, status, or structured rules."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=3, max_length=4000)
    campaign_type: str | None = Field(default=None, min_length=2, max_length=64)
    status: CampaignStatus | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    reparse_from_description: bool = False
    structured_config: StructuredCampaignConfig | None = None


class CampaignStatusUpdateRequest(BaseModel):
    """Toggle campaign lifecycle activation status."""

    model_config = ConfigDict(extra="forbid")

    status: CampaignStatus


class CampaignDetailResponse(BaseModel):
    """Full SQLite-backed campaign record with structured configuration and campaign rules."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    description: str
    campaign_type: str
    status: str
    allow_stacking: bool
    max_discount_pct: Decimal
    min_margin_floor_pct: Decimal
    structured_config: StructuredCampaignConfig | None = None
    parser_provider: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    rules: list[CampaignRuleSummary]
