"""Strict typed schemas for all 10 retail business configuration policy areas."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NonNegativeDecimal = Annotated[Decimal, Field(ge=Decimal("0"))]
PercentageDecimal = Annotated[Decimal, Field(ge=Decimal("0"), le=Decimal("100"))]


def _ensure_finite(value: Decimal | None) -> Decimal | None:
    if value is not None and not value.is_finite():
        raise ValueError("Numeric policy value must be finite.")
    return value


class PricingCostPolicy(BaseModel):
    """1. Pricing and cost rules."""

    model_config = ConfigDict(extra="forbid")

    minimum_selling_price: NonNegativeDecimal | None = None
    require_cost_basis_for_margin: bool
    allow_sale_below_cost: bool
    max_price_change_pct: PercentageDecimal | None = None

    @field_validator("minimum_selling_price", "max_price_change_pct")
    @classmethod
    def check_finite(cls, v: Decimal | None) -> Decimal | None:
        return _ensure_finite(v)


class MarginThresholdPolicy(BaseModel):
    """2. Minimum margin thresholds."""

    model_config = ConfigDict(extra="forbid")

    minimum_net_margin_pct: PercentageDecimal
    warning_margin_pct: PercentageDecimal | None = None

    @field_validator("minimum_net_margin_pct", "warning_margin_pct")
    @classmethod
    def check_finite(cls, v: Decimal | None) -> Decimal | None:
        return _ensure_finite(v)

    @model_validator(mode="after")
    def validate_warning_above_floor(self) -> "MarginThresholdPolicy":
        if (
            self.warning_margin_pct is not None
            and self.warning_margin_pct < self.minimum_net_margin_pct
        ):
            raise ValueError(
                "warning_margin_pct must be greater than or equal to minimum_net_margin_pct."
            )
        return self


class DiscountLimitPolicy(BaseModel):
    """3. Discount limits."""

    model_config = ConfigDict(extra="forbid")

    max_item_discount_pct: PercentageDecimal
    max_order_discount_pct: PercentageDecimal
    max_order_discount_amount: NonNegativeDecimal | None = None

    @field_validator(
        "max_item_discount_pct", "max_order_discount_pct", "max_order_discount_amount"
    )
    @classmethod
    def check_finite(cls, v: Decimal | None) -> Decimal | None:
        return _ensure_finite(v)


class PromotionCompatibilityPolicy(BaseModel):
    """4. Promotion compatibility."""

    model_config = ConfigDict(extra="forbid")

    allow_promotion_stacking: bool
    incompatible_promotion_pairs: list[tuple[str, str]]
    stacking_priority_mode: Literal[
        "highest_priority_first", "best_for_customer", "sequential"
    ]

    @field_validator("incompatible_promotion_pairs")
    @classmethod
    def validate_pairs(
        cls, pairs: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        cleaned: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for left, right in pairs:
            a = left.strip().upper()
            b = right.strip().upper()
            if not a or not b:
                raise ValueError("Promotion codes in incompatible pairs cannot be empty.")
            if a == b:
                raise ValueError(f"Promotion '{a}' cannot be incompatible with itself.")
            ordered = (a, b) if a <= b else (b, a)
            if ordered not in seen:
                seen.add(ordered)
                cleaned.append(ordered)
        return cleaned


class CouponRulePolicy(BaseModel):
    """5. Coupon stacking and usage limits."""

    model_config = ConfigDict(extra="forbid")

    max_coupons_per_order: int = Field(ge=0, le=50)
    allow_coupon_with_promotion: bool
    enforce_single_use_atomicity: bool
    enforce_validity_window: bool


class InventoryPolicy(BaseModel):
    """6. Inventory allocation and reservation policies."""

    model_config = ConfigDict(extra="forbid")

    availability_formula: Literal[
        "on_hand_minus_reserved_allocated_safety",
        "on_hand_minus_reserved",
        "on_hand_only",
    ]
    allow_negative_available_to_sell: bool
    reservation_ttl_seconds: int = Field(ge=0, le=86_400)
    concurrency_control_mode: Literal[
        "atomic_row_lock",
        "optimistic_version_check",
        "unprotected_demo",
    ]
    default_safety_stock: int = Field(ge=0)


class OrderCheckoutPolicy(BaseModel):
    """7. Order and checkout constraints."""

    model_config = ConfigDict(extra="forbid")

    max_quantity_per_sku: int | None = Field(default=None, ge=1)
    max_order_total: Decimal | None = Field(default=None, gt=Decimal("0"))
    require_reservation_before_commit: bool
    allow_partial_fulfillment: bool

    @field_validator("max_order_total")
    @classmethod
    def check_finite(cls, v: Decimal | None) -> Decimal | None:
        return _ensure_finite(v)


class ReturnRefundPolicy(BaseModel):
    """8. Return and refund policies."""

    model_config = ConfigDict(extra="forbid")

    return_window_days: int = Field(ge=0, le=3650)
    allow_partial_returns: bool
    max_refund_exceeds_paid_amount: bool
    idempotent_refund_enforcement: bool
    restock_on_return: bool


class LoyaltyRulePolicy(BaseModel):
    """9. Loyalty earning and redemption rules."""

    model_config = ConfigDict(extra="forbid")

    loyalty_enabled: bool
    earn_points_per_currency_unit: NonNegativeDecimal | None = None
    point_redemption_value: NonNegativeDecimal | None = None
    allow_loyalty_with_coupons: bool
    reverse_points_on_return: Literal["proportional", "full_on_any_return", "none"]

    @field_validator("earn_points_per_currency_unit", "point_redemption_value")
    @classmethod
    def check_finite(cls, v: Decimal | None) -> Decimal | None:
        return _ensure_finite(v)

    @model_validator(mode="after")
    def require_rates_when_enabled(self) -> "LoyaltyRulePolicy":
        if self.loyalty_enabled:
            if self.earn_points_per_currency_unit is None:
                raise ValueError(
                    "earn_points_per_currency_unit is required when loyalty_enabled is true."
                )
            if self.point_redemption_value is None:
                raise ValueError(
                    "point_redemption_value is required when loyalty_enabled is true."
                )
        return self


class ChannelPolicyOverride(BaseModel):
    """Channel-specific policy override."""

    model_config = ConfigDict(extra="forbid")

    channel_code: str = Field(min_length=1, max_length=64)
    minimum_selling_price: NonNegativeDecimal | None = None
    minimum_net_margin_pct: PercentageDecimal | None = None
    max_order_discount_pct: PercentageDecimal | None = None
    allow_promotion_stacking: bool | None = None
    max_coupons_per_order: int | None = Field(default=None, ge=0, le=50)
    safety_stock_buffer: int | None = Field(default=None, ge=0)

    @field_validator("channel_code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        return v.strip().upper()


class LocationPolicyOverride(BaseModel):
    """Store/warehouse-specific policy override."""

    model_config = ConfigDict(extra="forbid")

    location_code: str = Field(min_length=1, max_length=64)
    safety_stock_buffer: int | None = Field(default=None, ge=0)
    reservation_ttl_seconds: int | None = Field(default=None, ge=0, le=86_400)
    allow_negative_available_to_sell: bool | None = None

    @field_validator("location_code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        return v.strip().upper()


class ChannelLocationOverridesPolicy(BaseModel):
    """10. Channel-specific and store-specific overrides."""

    model_config = ConfigDict(extra="forbid")

    channel_overrides: list[ChannelPolicyOverride]
    location_overrides: list[LocationPolicyOverride]

    @model_validator(mode="after")
    def validate_unique_targets(self) -> "ChannelLocationOverridesPolicy":
        ch_codes = [c.channel_code for c in self.channel_overrides]
        if len(ch_codes) != len(set(ch_codes)):
            raise ValueError("Duplicate channel_code in channel_overrides.")
        loc_codes = [loc.location_code for loc in self.location_overrides]
        if len(loc_codes) != len(set(loc_codes)):
            raise ValueError("Duplicate location_code in location_overrides.")
        return self


class BusinessPolicyPayload(BaseModel):
    """Complete 10-area business configuration policy document."""

    model_config = ConfigDict(extra="forbid")

    pricing_cost: PricingCostPolicy
    margin_thresholds: MarginThresholdPolicy
    discount_limits: DiscountLimitPolicy
    promotion_compatibility: PromotionCompatibilityPolicy
    coupon_rules: CouponRulePolicy
    inventory_policy: InventoryPolicy
    order_checkout: OrderCheckoutPolicy
    return_refund: ReturnRefundPolicy
    loyalty_rules: LoyaltyRulePolicy
    overrides: ChannelLocationOverridesPolicy


class BusinessConfigurationCreateRequest(BaseModel):
    """Create a new business configuration with an initial draft version."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=255)
    description: str = Field(default="", max_length=500)
    change_reason: str = Field(min_length=3, max_length=500)
    policy_payload: BusinessPolicyPayload


class ConfigurationVersionCreateRequest(BaseModel):
    """Create a new draft configuration version (explicit or cloned from existing version)."""

    model_config = ConfigDict(extra="forbid")

    change_reason: str = Field(min_length=3, max_length=500)
    source_version_id: uuid.UUID | None = None
    policy_payload: BusinessPolicyPayload | None = None

    @model_validator(mode="after")
    def check_source_or_payload(self) -> "ConfigurationVersionCreateRequest":
        if self.source_version_id is None and self.policy_payload is None:
            raise ValueError("Provide either policy_payload or source_version_id.")
        return self


class ConfigurationVersionUpdateRequest(BaseModel):
    """Update a mutable draft configuration version."""

    model_config = ConfigDict(extra="forbid")

    change_reason: str = Field(min_length=3, max_length=500)
    policy_payload: BusinessPolicyPayload


class ConfigurationPublishRequest(BaseModel):
    """Publish a specific configuration version (or latest draft if version_id omitted)."""

    model_config = ConfigDict(extra="forbid")

    version_id: uuid.UUID | None = None
    change_reason: str | None = Field(default=None, min_length=3, max_length=500)


class BusinessConfigurationVersionResponse(BaseModel):
    """Public configuration version record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    configuration_id: uuid.UUID
    version_number: int
    status: str
    policy_payload: dict[str, Any]
    change_reason: str
    content_hash: str
    created_by_user_id: uuid.UUID | None
    updated_by_user_id: uuid.UUID | None
    published_by_user_id: uuid.UUID | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class BusinessConfigurationResponse(BaseModel):
    """Configuration header summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    description: str
    active_published_version_id: uuid.UUID | None
    created_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class BusinessConfigurationDetailResponse(BusinessConfigurationResponse):
    """Configuration header with full version history."""

    versions: list[BusinessConfigurationVersionResponse]


class PolicyDiffEntry(BaseModel):
    """Single structural difference between two policy versions."""

    path: str
    change_type: Literal["added", "removed", "modified"]
    old_value: Any = None
    new_value: Any = None


class ConfigurationCompareResponse(BaseModel):
    """Comparison between two versions of a business configuration."""

    configuration_id: uuid.UUID
    from_version: int
    to_version: int
    from_content_hash: str
    to_content_hash: str
    difference_count: int
    differences: list[PolicyDiffEntry]
