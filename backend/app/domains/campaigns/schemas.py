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
CampaignChannel = Literal["ecommerce", "physical_store", "pos", "marketplace", "mobile_app"]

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
    eligible_product_skus: list[str] = Field(default_factory=list)
    applicable_channels: list[CampaignChannel] = Field(default_factory=list)
    minimum_cart_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    maximum_discount_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    allow_loyalty_coupon: bool = True
    coupon_code: str | None = Field(default=None, max_length=64)
    coupon_discount_type: CampaignDiscountType | None = None
    coupon_discount_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    coupon_eligibility: str | None = Field(default=None, max_length=500)
    coupon_max_uses: int | None = Field(default=None, ge=1)
    coupon_per_customer_limit: int | None = Field(default=None, ge=1)
    loyalty_points_enabled: bool = True
    loyalty_points_earned: int = Field(default=1, ge=0, le=100000)
    loyalty_redemption_conditions: str = Field(default="", max_length=1000)
    currency: str = Field(default="INR", min_length=3, max_length=10)
    minimum_margin_percent: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    inventory_validation: bool = True
    price_validation: bool = True
    refund_points_reversal: bool = True
    channel_restrictions: list[CampaignChannel] = Field(default_factory=list)
    customer_eligibility: str = Field(default="", max_length=1000)
    promotion_priority: int = Field(default=1, ge=1, le=1000)
    rule_combinations: list[str] = Field(default_factory=list)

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

    @field_validator("eligible_product_skus")
    @classmethod
    def clean_skus(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for raw in value:
            cleaned = raw.strip().upper()
            if not cleaned:
                continue
            if _UNSAFE_CODE_RE.search(cleaned):
                raise ValueError("eligible_product_skus contains disallowed content.")
            if cleaned not in seen:
                seen.add(cleaned)
                result.append(cleaned)
        return result

    @field_validator("coupon_code")
    @classmethod
    def clean_coupon_code(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip().upper()
        if not re.fullmatch(r"[A-Z0-9_-]{2,64}", cleaned):
            raise ValueError(
                "coupon_code may only contain letters, numbers, underscores, and hyphens."
            )
        return cleaned

    @model_validator(mode="after")
    def validate_discount_bounds(self) -> "StructuredCampaignConfig":
        if self.discount_type == "percentage" and self.discount_value > Decimal("100"):
            raise ValueError("Percentage discount_value cannot exceed 100.")
        if (
            self.coupon_discount_type == "percentage"
            and self.coupon_discount_value is not None
            and self.coupon_discount_value > Decimal("100")
        ):
            raise ValueError("Percentage coupon_discount_value cannot exceed 100.")
        return self

    @field_serializer(
        "discount_value",
        "minimum_cart_value",
        "maximum_discount_amount",
        "coupon_discount_value",
        when_used="json",
    )
    def serialize_decimal(self, value: Decimal | None) -> int | float | None:
        serialized = _serialize_decimal_number(value)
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

    @model_validator(mode="after")
    def validate_campaign_window(self) -> "CampaignCreateRequest":
        if (
            self.starts_at is not None
            and self.ends_at is not None
            and self.ends_at <= self.starts_at
        ):
            raise ValueError("ends_at must be later than starts_at.")
        return self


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

    @model_validator(mode="after")
    def validate_campaign_window(self) -> "CampaignUpdateRequest":
        if (
            self.starts_at is not None
            and self.ends_at is not None
            and self.ends_at <= self.starts_at
        ):
            raise ValueError("ends_at must be later than starts_at.")
        return self


class CampaignValidationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    structured_config: StructuredCampaignConfig


class CampaignRiskItem(BaseModel):
    code: str
    severity: Literal["info", "warning", "critical"]
    message: str
    basis: str
    preliminary: bool = True


class CampaignValidationResponse(BaseModel):
    """Deterministic configuration checks, not a launch-readiness decision."""

    configuration_valid: bool = True
    checks: list[str] = Field(default_factory=list)
    risks: list[CampaignRiskItem] = Field(default_factory=list)
    evaluated_product_count: int = 0
    safety_verdict: Literal["not_evaluated"] = "not_evaluated"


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
