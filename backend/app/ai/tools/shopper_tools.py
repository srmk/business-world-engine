"""Allowlisted virtual shopper tool declarations and strict Pydantic validators."""

import re
from decimal import Decimal
from typing import Any, Literal

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.core.exceptions import AIServiceError

_SQL_KEYWORD_RE = re.compile(
    r"(?:\b(?:SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|UNION)\b\s+.*?\b(?:FROM|INTO|TABLE|SET|WHERE)\b)",
    re.IGNORECASE,
)


def _reject_sql(value: str) -> str:
    cleaned = value.strip()
    if _SQL_KEYWORD_RE.search(cleaned):
        raise ValueError("Tool arguments must not contain raw SQL statements.")
    return cleaned


class BrowseProductArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str = Field(..., min_length=1, max_length=64)

    @field_validator("product_id")
    @classmethod
    def check_safe(cls, v: str) -> str:
        return _reject_sql(v)


class CheckInventoryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str = Field(..., min_length=1, max_length=64)

    @field_validator("product_id")
    @classmethod
    def check_safe(cls, v: str) -> str:
        return _reject_sql(v)


class CheckPricingArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str = Field(..., min_length=1, max_length=64)

    @field_validator("product_id")
    @classmethod
    def check_safe(cls, v: str) -> str:
        return _reject_sql(v)


class AddToCartArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(..., min_length=1, max_length=64)
    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=1, le=50)
    channel_type: Literal["ecommerce", "physical_store"] = "ecommerce"


class ApplyPromotionsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(..., min_length=1, max_length=64)
    coupon_codes: list[str] = Field(default_factory=list, max_length=10)
    channel_type: Literal["ecommerce", "physical_store"] = "ecommerce"


class PlaceOrderItemArg(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=1, le=50)


class PlaceOrderArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str = Field(..., min_length=1, max_length=64)
    channel_type: Literal["ecommerce", "physical_store"] = "ecommerce"
    items: list[PlaceOrderItemArg] = Field(..., min_length=1, max_length=20)
    coupon_codes: list[str] = Field(default_factory=list, max_length=10)
    loyalty_points_to_redeem: int = Field(default=0, ge=0, le=100_000)


class RequestReturnArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(..., min_length=1, max_length=64)
    product_id: str | None = Field(default=None, max_length=64)
    quantity: int = Field(default=1, ge=1, le=50)
    channel_type: Literal["ecommerce", "physical_store"] = "physical_store"
    reason: str = Field(default="Customer simulation return", max_length=255)


class RequestRefundArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    return_id: str = Field(..., min_length=1, max_length=64)
    amount: Decimal | None = Field(default=None, gt=Decimal("0.00"))


TOOL_ARG_VALIDATORS: dict[str, type[BaseModel]] = {
    "browse_product": BrowseProductArgs,
    "check_inventory": CheckInventoryArgs,
    "check_pricing": CheckPricingArgs,
    "add_to_cart": AddToCartArgs,
    "apply_promotions": ApplyPromotionsArgs,
    "place_order": PlaceOrderArgs,
    "request_return": RequestReturnArgs,
    "request_refund": RequestRefundArgs,
}

TOOL_DESCRIPTIONS: dict[str, str] = {
    "browse_product": "Inspect product attributes, bounds, and current selling price.",
    "check_inventory": "Check shared omnichannel inventory quantity for a product SKU or ID.",
    "check_pricing": "Inspect effective catalog price bounds and gross margin details.",
    "add_to_cart": "Add an eligible item and quantity to the shopper's cart.",
    "apply_promotions": "Test applying one or more coupon codes to the shopper's cart.",
    "place_order": "Execute simulated checkout for items via ecommerce or physical_store.",
    "request_return": "Return previously purchased units at ecommerce or physical_store.",
    "request_refund": "Request monetary refund for a completed return record.",
}

ALLOWLISTED_TOOL_NAMES: tuple[str, ...] = tuple(TOOL_ARG_VALIDATORS.keys())


def build_google_genai_shopper_tools() -> list[types.Tool]:
    """Build official google-genai FunctionDeclaration schemas for shopper actions."""
    declarations = [
        types.FunctionDeclaration(
            name=tool_name,
            description=TOOL_DESCRIPTIONS[tool_name],
            parameters_json_schema=schema_cls.model_json_schema(),
        )
        for tool_name, schema_cls in TOOL_ARG_VALIDATORS.items()
    ]
    return [types.Tool(function_declarations=declarations)]


def validate_allowlisted_tool_call(
    tool_name: str,
    raw_arguments: dict[str, Any],
) -> tuple[str, BaseModel]:
    """Enforce allowlist and Pydantic validation on any tool call emitted by Gemini."""
    normalized = tool_name.strip()
    validator_cls = TOOL_ARG_VALIDATORS.get(normalized)
    if validator_cls is None:
        raise AIServiceError(
            message=f"Tool '{tool_name}' is not in the allowlisted simulation commands.",
            code="DISALLOWED_AI_TOOL_CALL",
            status_code=422,
            details=[{"tool_name": tool_name, "allowed_tools": list(ALLOWLISTED_TOOL_NAMES)}],
        )

    for k, v in raw_arguments.items():
        if isinstance(v, str):
            try:
                _reject_sql(v)
            except ValueError as exc:
                raise AIServiceError(
                    message=str(exc),
                    code="DISALLOWED_AI_SQL_INPUT",
                    status_code=422,
                    details=[{"argument": k}],
                ) from exc

    try:
        validated = validator_cls.model_validate(raw_arguments)
    except Exception as exc:
        raise AIServiceError(
            message=f"Tool '{normalized}' arguments failed strict validation: {exc}",
            code="INVALID_AI_TOOL_ARGS",
            status_code=422,
        ) from exc

    return normalized, validated
