"""Strict Pydantic v2 schemas for omnichannel test scenarios and invariants."""

import re
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ai.schemas.persona import PersonaCategory

ScenarioCategory = Literal[
    "promotion_discount_stacking",
    "pricing_margin_violation",
    "concurrent_inventory_race",
    "cross_channel_return_loyalty",
    "coupon_reuse_limit",
    "duplicate_refund",
    "loyalty_inconsistency",
]

AllowlistedCommand = Literal[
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

InvariantId = Literal[
    "INV_PRICE_FLOOR",
    "INV_DISCOUNT_LIMIT",
    "INV_MARGIN_FLOOR",
    "INV_CHANNEL_PRICE_POLICY",
    "INV_PROMO_STACKING",
    "INV_COUPON_SINGLE_USE_ATOMIC",
    "INV_COUPON_VALIDITY",
    "INV_STOCK_NON_NEGATIVE",
    "INV_SINGLE_UNIT_NO_OVERSELL",
    "INV_RESERVATION_EXPIRY",
    "INV_DUPLICATE_CMD_IDEMPOTENT",
    "INV_REFUND_ELIGIBLE_AMOUNT",
    "INV_DUPLICATE_REFUND_IDEMPOTENT",
    "INV_RETURN_ELIGIBLE_QTY",
    "INV_LOYALTY_REVERSAL_CONSISTENT",
    "INV_ORDER_STATE_TRANSITION",
    "INV_FAILED_CHECKOUT_NO_RESERVATION",
]

SCENARIO_CATEGORY_DESCRIPTIONS: dict[ScenarioCategory, str] = {
    "promotion_discount_stacking": (
        "Tests incompatible promotions, coupon+promo stacking, and discount caps."
    ),
    "pricing_margin_violation": (
        "Tests minimum selling price floor, net margin floor, and channel pricing parity."
    ),
    "concurrent_inventory_race": (
        "Executes parallel online and POS checkouts competing for the final inventory unit."
    ),
    "cross_channel_return_loyalty": (
        "Tests online purchase followed by POS return and loyalty reversal consistency."
    ),
    "coupon_reuse_limit": (
        "Tests single-use coupon atomicity, expiration windows, and per-customer caps."
    ),
    "duplicate_refund": (
        "Submits duplicate or excess refund attempts to verify idempotency and caps."
    ),
    "loyalty_inconsistency": (
        "Tests points earn, redeem, return reversal, and discount compatibility."
    ),
}

CATEGORY_REQUIRED_DOMAINS: dict[ScenarioCategory, tuple[str, ...]] = {
    "promotion_discount_stacking": ("product_variants", "inventory", "prices", "promotions"),
    "pricing_margin_violation": ("product_variants", "prices"),
    "concurrent_inventory_race": ("product_variants", "inventory", "prices"),
    "cross_channel_return_loyalty": ("product_variants", "inventory", "prices"),
    "coupon_reuse_limit": ("product_variants", "inventory", "prices", "coupons"),
    "duplicate_refund": ("product_variants", "inventory", "prices"),
    "loyalty_inconsistency": ("product_variants", "inventory", "prices"),
}

CATEGORY_RECOMMENDED_INVARIANTS: dict[ScenarioCategory, tuple[InvariantId, ...]] = {
    "promotion_discount_stacking": (
        "INV_PROMO_STACKING",
        "INV_DISCOUNT_LIMIT",
        "INV_PRICE_FLOOR",
    ),
    "pricing_margin_violation": (
        "INV_PRICE_FLOOR",
        "INV_MARGIN_FLOOR",
        "INV_CHANNEL_PRICE_POLICY",
    ),
    "concurrent_inventory_race": (
        "INV_SINGLE_UNIT_NO_OVERSELL",
        "INV_STOCK_NON_NEGATIVE",
        "INV_FAILED_CHECKOUT_NO_RESERVATION",
    ),
    "cross_channel_return_loyalty": (
        "INV_RETURN_ELIGIBLE_QTY",
        "INV_REFUND_ELIGIBLE_AMOUNT",
        "INV_LOYALTY_REVERSAL_CONSISTENT",
    ),
    "coupon_reuse_limit": (
        "INV_COUPON_SINGLE_USE_ATOMIC",
        "INV_COUPON_VALIDITY",
        "INV_DISCOUNT_LIMIT",
    ),
    "duplicate_refund": (
        "INV_DUPLICATE_REFUND_IDEMPOTENT",
        "INV_REFUND_ELIGIBLE_AMOUNT",
    ),
    "loyalty_inconsistency": (
        "INV_LOYALTY_REVERSAL_CONSISTENT",
        "INV_PRICE_FLOOR",
    ),
}

UNSAFE_SCENARIO_RE = re.compile(
    r"(?i)(https?://|<script|eval\s*\(|exec\s*\(|__import__|subprocess\.|os\.system|"
    r"curl\s+|wget\s+|production_write|prod_endpoint|drop\s+table)"
)

MAX_ACTORS_LIMIT = 20
MAX_STEPS_PER_ACTOR = 25
MAX_TOTAL_STEPS_LIMIT = 100
MAX_DURATION_SECONDS_LIMIT = 300


def _assert_safe_str(val: str, label: str) -> str:
    cleaned = val.strip()
    if UNSAFE_SCENARIO_RE.search(cleaned):
        raise ValueError(
            f"{label} contains prohibited URL, executable code, or production-write reference."
        )
    return cleaned


class ScenarioStep(BaseModel):
    """Single allowlisted action inside a virtual actor's journey."""

    model_config = ConfigDict(extra="forbid")

    step_order: int = Field(ge=1, le=MAX_STEPS_PER_ACTOR)
    command: AllowlistedCommand
    channel_type: Literal["online", "pos", "marketplace"]
    location_code: str | None = Field(default=None, max_length=64)
    parameters: dict[str, str | int | bool | Decimal] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=120)
    preconditions: list[str] = Field(default_factory=list, max_length=6)

    @field_validator("parameters")
    @classmethod
    def check_safe_parameters(
        cls, params: dict[str, str | int | bool | Decimal]
    ) -> dict[str, str | int | bool | Decimal]:
        for key, val in params.items():
            _assert_safe_str(key, "step parameter key")
            if isinstance(val, str):
                _assert_safe_str(val, f"step parameter '{key}'")
        return params

    @field_validator("preconditions")
    @classmethod
    def check_safe_preconditions(cls, items: list[str]) -> list[str]:
        return [_assert_safe_str(item, "precondition") for item in items]


class ActorJourneyPlan(BaseModel):
    """Virtual shopper or store staff journey plan."""

    model_config = ConfigDict(extra="forbid")

    actor_key: str = Field(min_length=1, max_length=64)
    persona_category: PersonaCategory
    persona_id: str | None = Field(default=None, max_length=64)
    channel_type: Literal["online", "pos", "marketplace"]
    concurrency_group: str | None = Field(default=None, max_length=64)
    steps: list[ScenarioStep] = Field(min_length=1, max_length=MAX_STEPS_PER_ACTOR)

    @field_validator("actor_key")
    @classmethod
    def check_actor_key(cls, v: str) -> str:
        return _assert_safe_str(v, "actor_key")

    @model_validator(mode="after")
    def check_step_ordering(self) -> "ActorJourneyPlan":
        orders = [s.step_order for s in self.steps]
        if len(orders) != len(set(orders)):
            raise ValueError("Duplicate step_order values inside actor journey.")
        return self


class ScenarioLimits(BaseModel):
    """Execution bounds preventing runaway simulation resource usage."""

    model_config = ConfigDict(extra="forbid")

    max_actors: int = Field(ge=1, le=MAX_ACTORS_LIMIT)
    max_total_steps: int = Field(ge=1, le=MAX_TOTAL_STEPS_LIMIT)
    max_duration_seconds: int = Field(ge=1, le=MAX_DURATION_SECONDS_LIMIT)
    concurrent_execution: bool = False


class ScenarioPayload(BaseModel):
    """Structured omnichannel test scenario contract."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=3, max_length=200)
    category: ScenarioCategory
    description: str = Field(min_length=10, max_length=600)
    required_data_domains: list[str] = Field(min_length=1, max_length=11)
    target_invariants: list[InvariantId] = Field(min_length=1, max_length=10)
    actor_journeys: list[ActorJourneyPlan] = Field(min_length=1, max_length=MAX_ACTORS_LIMIT)
    limits: ScenarioLimits
    expected_outcome: str = Field(min_length=5, max_length=400)

    @field_validator("name", "description", "expected_outcome")
    @classmethod
    def check_safe_text(cls, v: str) -> str:
        return _assert_safe_str(v, "scenario text")

    @model_validator(mode="after")
    def check_actor_keys_unique(self) -> "ScenarioPayload":
        keys = [a.actor_key for a in self.actor_journeys]
        if len(keys) != len(set(keys)):
            raise ValueError("Actor keys within a scenario must be unique.")
        return self


class ScenarioBatchOutput(BaseModel):
    """Structured JSON envelope expected from AI scenario providers."""

    model_config = ConfigDict(extra="forbid")

    scenarios: list[ScenarioPayload] = Field(min_length=1, max_length=7)


class ValidationGateResult(BaseModel):
    """Outcome for one of the 6 scenario validation gates."""

    gate: str
    passed: bool
    messages: list[str] = Field(default_factory=list)


class ScenarioValidationReport(BaseModel):
    """Complete 6-gate validation report for a scenario."""

    passed: bool
    gates: list[ValidationGateResult]
    checked_config_version_id: str | None = None
    checked_snapshot_id: str | None = None
    extra_metadata: dict[str, Any] = Field(default_factory=dict)
