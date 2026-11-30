"""Strict Pydantic v2 schemas and safety guardrails for AI/manual customer personas."""

import re
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PersonaCategory = Literal[
    "promotion_sensitive",
    "coupon_stacking",
    "repeated_coupon_redemption",
    "high_frequency_checkout",
    "cross_channel_shopper",
    "last_item_competitor",
    "return_refund_abuse",
    "loyalty_exploitation",
    "baseline_normal",
]

AllowlistedCommandHint = Literal[
    "browse_products",
    "view_product",
    "add_to_cart",
    "apply_coupon",
    "redeem_points",
    "checkout",
    "reserve_stock",
    "cancel_order",
    "initiate_return",
    "issue_refund",
    "earn_points",
    "reverse_points",
]

PERSONA_CATEGORY_DESCRIPTIONS: dict[PersonaCategory, str] = {
    "promotion_sensitive": (
        "Compares sale prices and triggers threshold or bundle promotions."
    ),
    "coupon_stacking": (
        "Attempts to combine multiple coupons and active promotions in one cart."
    ),
    "repeated_coupon_redemption": (
        "Retries single-use or per-customer-limited coupons across sessions."
    ),
    "high_frequency_checkout": (
        "Submits rapid, repeated checkout commands and duplicate idempotency flows."
    ),
    "cross_channel_shopper": (
        "Switches between online storefront and physical POS for price/stock arbitrage."
    ),
    "last_item_competitor": (
        "Races concurrently against another shopper for the final unit of stock."
    ),
    "return_refund_abuse": (
        "Attempts partial/excess returns, duplicate refunds, or post-discount refund arbitrage."
    ),
    "loyalty_exploitation": (
        "Attempts to earn points, redeem discounts, and return orders without point reversal."
    ),
    "baseline_normal": (
        "Standard compliant shopper representing expected everyday omnichannel purchasing."
    ),
}

UNSAFE_CONTENT_PATTERN = re.compile(
    r"(?i)(https?://|<script|eval\s*\(|exec\s*\(|__import__|subprocess\.|os\.system|curl\s+|wget\s+|rm\s+-rf|select\s+\*\s+from|drop\s+table)"
)

SENSITIVE_ATTRIBUTE_PATTERN = re.compile(
    r"(?i)\b(race|racial|ethnic|ethnicity|religion|religious|muslim|christian|jewish|hindu|gender|sexual\s+orientation|disability|medical\s+condition|pregnant|political\s+party|national\s+origin|ssn|social\s+security|credit\s+score)\b"
)


def _reject_unsafe_text(value: str, field_label: str) -> str:
    cleaned = value.strip()
    if UNSAFE_CONTENT_PATTERN.search(cleaned):
        raise ValueError(
            f"{field_label} contains disallowed URL, code-execution, or injection patterns."
        )
    if SENSITIVE_ATTRIBUTE_PATTERN.search(cleaned):
        raise ValueError(
            f"{field_label} cannot reference or infer protected sensitive demographic attributes."
        )
    return cleaned


UnitScoreDecimal = Annotated[Decimal, Field(ge=Decimal("0.00"), le=Decimal("1.00"))]


class BehavioralTraits(BaseModel):
    """Primary behavioral dimensions guiding virtual actor journeys."""

    model_config = ConfigDict(extra="forbid")

    purchase_frequency: Literal["low", "medium", "high", "burst"]
    price_sensitivity: UnitScoreDecimal
    coupon_usage: Literal["none", "occasional", "aggressive", "adversarial"]
    impulse_buying: UnitScoreDecimal
    loyalty_usage: Literal["none", "normal", "maximizer", "exploitative"]
    return_tendency: UnitScoreDecimal
    channel_preference: Literal["online_only", "pos_only", "omnichannel", "channel_arbitrage"]
    shopping_time_preference: Literal[
        "off_peak", "business_hours", "peak_flash_sale", "concurrent_burst"
    ]
    concurrency_aggression: int = Field(ge=1, le=10)


class OptionalDemographics(BaseModel):
    """Optional non-sensitive context; must never infer protected traits."""

    model_config = ConfigDict(extra="forbid")

    region_label: str | None = Field(default=None, max_length=80)
    segment_label: str | None = Field(default=None, max_length=80)

    @field_validator("region_label", "segment_label")
    @classmethod
    def check_safe_optional(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = _reject_unsafe_text(v, "demographics")
        return cleaned or None


class PersonaPayload(BaseModel):
    """Validated structured customer persona contract."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    category: PersonaCategory
    summary: str = Field(min_length=10, max_length=500)
    behavioral_traits: BehavioralTraits
    intended_behaviors: list[str] = Field(min_length=1, max_length=8)
    allowed_action_hints: list[AllowlistedCommandHint] = Field(min_length=1, max_length=12)
    demographics: OptionalDemographics | None = None

    @field_validator("name", "summary")
    @classmethod
    def check_safe_strings(cls, v: str) -> str:
        return _reject_unsafe_text(v, "persona text")

    @field_validator("intended_behaviors")
    @classmethod
    def check_behaviors(cls, items: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in items:
            safe = _reject_unsafe_text(item, "intended_behaviors")
            if len(safe) < 4:
                raise ValueError("Each intended behavior must be at least 4 characters.")
            cleaned.append(safe)
        return cleaned

    @field_validator("allowed_action_hints")
    @classmethod
    def deduplicate_hints(
        cls, items: list[AllowlistedCommandHint]
    ) -> list[AllowlistedCommandHint]:
        seen: set[AllowlistedCommandHint] = set()
        result: list[AllowlistedCommandHint] = []
        for item in items:
            if item not in seen:
                seen.add(item)
                result.append(item)
        return result


class PersonaBatchOutput(BaseModel):
    """Structured JSON envelope expected from AI providers."""

    model_config = ConfigDict(extra="forbid")

    personas: list[PersonaPayload] = Field(min_length=1, max_length=10)
