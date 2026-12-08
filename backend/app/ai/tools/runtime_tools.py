"""Strict Pydantic definitions and Google Gen AI FunctionDeclarations for 10 shopper tools."""

import re
from decimal import Decimal
from typing import Any, Literal

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.core.exceptions import AIServiceError

_SQL_INJECTION_RE = re.compile(
    r"(?:\b(?:SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|UNION)\b\s+.*?\b(?:FROM|INTO|TABLE|SET|WHERE)\b)",
    re.IGNORECASE,
)


def _ensure_no_sql(val: str) -> str:
    cleaned = val.strip()
    if _SQL_INJECTION_RE.search(cleaned):
        raise ValueError("SQL statements are strictly forbidden in agent tool arguments.")
    return cleaned


class SearchProductsToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str | None = Field(default=None, max_length=64)
    query: str | None = Field(default=None, max_length=120)
    active_only: bool = True


class ViewProductDetailsToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(..., min_length=1, max_length=64)

    @field_validator("product_id")
    @classmethod
    def check_id(cls, v: str) -> str:
        return _ensure_no_sql(v)


class CheckInventoryToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(..., min_length=1, max_length=64)


class ViewCampaignToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_id: str | None = Field(default=None, max_length=64)


class ApplyCouponItemArg(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=1, le=50)


class ApplyCouponToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coupon_codes: list[str] = Field(..., min_length=1, max_length=10)
    items: list[ApplyCouponItemArg] = Field(default_factory=list, max_length=20)
    channel_type: Literal["ecommerce", "physical_store"] | None = None


class AddToCartToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=1, le=50)
    channel_type: Literal["ecommerce", "physical_store"] | None = None


class PurchaseProductItemArg(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=1, le=50)


class PurchaseProductToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[PurchaseProductItemArg] | None = Field(default=None, max_length=20)
    coupon_codes: list[str] = Field(default_factory=list, max_length=10)
    loyalty_points_to_redeem: int = Field(default=0, ge=0, le=100_000)
    channel_type: Literal["ecommerce", "physical_store"] | None = None


class RequestReturnToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(..., min_length=1, max_length=64)
    product_id: str | None = Field(default=None, max_length=64)
    quantity: int = Field(default=1, ge=1, le=50)
    channel_type: Literal["ecommerce", "physical_store"] = "physical_store"
    reason: str = Field(default="Autonomous shopper return", max_length=255)


class RequestRefundToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    return_id: str = Field(..., min_length=1, max_length=64)
    amount: Decimal | None = Field(default=None, gt=Decimal("0.00"))


class CheckLoyaltyPointsToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


RUNTIME_TOOL_SCHEMAS: dict[str, type[BaseModel]] = {
    "search_products": SearchProductsToolArgs,
    "view_product_details": ViewProductDetailsToolArgs,
    "check_inventory": CheckInventoryToolArgs,
    "view_campaign": ViewCampaignToolArgs,
    "apply_coupon": ApplyCouponToolArgs,
    "add_to_cart": AddToCartToolArgs,
    "purchase_product": PurchaseProductToolArgs,
    "request_return": RequestReturnToolArgs,
    "request_refund": RequestRefundToolArgs,
    "check_loyalty_points": CheckLoyaltyPointsToolArgs,
}

RUNTIME_TOOL_DESCRIPTIONS: dict[str, str] = {
    "search_products": "Search active UrbanStyle products by optional category or keyword.",
    "view_product_details": (
        "View full product details, pricing bounds, and margin data for an item."
    ),
    "check_inventory": "Check current shared ecommerce and store stock availability for a product.",
    "view_campaign": "Inspect active promotional campaign rules, discounts, and coupons.",
    "apply_coupon": "Apply one or more coupon codes to the shopper's active cart or items.",
    "add_to_cart": "Add a product and quantity into the shopper's SQLite shopping cart.",
    "purchase_product": "Place an actual order (direct items or active cart) in the database.",
    "request_return": "Return purchased unit(s) from an order across ecommerce or physical store.",
    "request_refund": "Request monetary refund for a completed return record.",
    "check_loyalty_points": (
        "Check the shopper's current loyalty balance and recent ledger entries."
    ),
}

RUNTIME_TOOL_NAMES: tuple[str, ...] = tuple(RUNTIME_TOOL_SCHEMAS.keys())


def build_runtime_gemini_tools() -> list[types.Tool]:
    """Generate official Google Gen AI FunctionDeclaration schemas for the 10 runtime tools."""
    declarations = [
        types.FunctionDeclaration(
            name=name,
            description=RUNTIME_TOOL_DESCRIPTIONS[name],
            parameters_json_schema=schema_cls.model_json_schema(),
        )
        for name, schema_cls in RUNTIME_TOOL_SCHEMAS.items()
    ]
    return [types.Tool(function_declarations=declarations)]


def validate_runtime_tool_call(
    tool_name: str,
    raw_arguments: dict[str, Any],
) -> tuple[str, BaseModel]:
    """Strictly validate tool name allowlist, SQL absence, and Pydantic argument schema."""
    normalized = tool_name.strip()
    schema_cls = RUNTIME_TOOL_SCHEMAS.get(normalized)
    if schema_cls is None:
        raise AIServiceError(
            message=f"Tool '{tool_name}' is not in the 10 allowlisted runtime shopper tools.",
            code="DISALLOWED_RUNTIME_TOOL",
            status_code=422,
            details=[{"tool_name": tool_name, "allowed_tools": list(RUNTIME_TOOL_NAMES)}],
        )

    def _scan(value: Any) -> None:
        if isinstance(value, str):
            _ensure_no_sql(value)
        elif isinstance(value, list):
            for entry in value:
                _scan(entry)
        elif isinstance(value, dict):
            for entry in value.values():
                _scan(entry)

    try:
        _scan(raw_arguments)
    except ValueError as exc:
        raise AIServiceError(
            message=str(exc),
            code="DISALLOWED_RUNTIME_SQL_INPUT",
            status_code=422,
        ) from exc

    try:
        validated = schema_cls.model_validate(raw_arguments)
    except Exception as exc:
        raise AIServiceError(
            message=f"Invalid arguments for tool '{normalized}': {exc}",
            code="INVALID_RUNTIME_TOOL_ARGS",
            status_code=422,
        ) from exc

    return normalized, validated
