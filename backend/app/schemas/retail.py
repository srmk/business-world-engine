"""Pydantic request and response contracts for all 9 mock retail business services."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.domains.simulation.modes import SimulationMode

ChannelLiteral = Literal["ecommerce", "physical_store"]


# --- Pricing Service ---


class PriceValidationResult(BaseModel):
    """Deterministic unit price validation breakdown against permitted product bounds."""

    is_valid: bool
    validated_unit_price: Decimal
    minimum_permitted_price: Decimal
    maximum_permitted_price: Decimal
    unit_margin_amount: Decimal
    unit_margin_pct: Decimal
    reason: str = "Unit price within permitted catalog bounds."


class ProductPricingResponse(BaseModel):
    """Detailed product pricing, margin, and validation response."""

    product_id: uuid.UUID
    sku: str
    product_name: str
    currency: str
    cost_price: Decimal
    normal_selling_price: Decimal
    minimum_permitted_price: Decimal
    maximum_permitted_price: Decimal
    current_selling_price: Decimal
    campaign_min_margin_floor_pct: Decimal
    loyalty_eligible: bool
    mode: SimulationMode
    price_validation: PriceValidationResult


# --- Promotion Service ---


class CouponSummary(BaseModel):
    """Coupon linked to a promotion."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    single_use: bool
    max_uses: int | None
    uses_count: int
    per_customer_limit: int | None
    expires_at: datetime | None
    is_active: bool


class PromotionSummary(BaseModel):
    """Active promotional offer and associated redeemable coupons."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    discount_type: str
    discount_value: Decimal
    stackable: bool
    priority: int
    applicable_channel: str
    is_active: bool
    coupons: list[CouponSummary]


class PricingLineInput(BaseModel):
    """Line item supplied for promotion evaluation."""

    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(..., ge=1, le=500)
    proposed_unit_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))


class ApplyPromotionsRequest(BaseModel):
    """Request to evaluate or apply coupons/promotions against items or an active cart."""

    customer_id: str | None = Field(default=None, min_length=1, max_length=64)
    channel_type: ChannelLiteral = "ecommerce"
    coupon_codes: list[str] = Field(default_factory=list)
    promotion_codes: list[str] = Field(default_factory=list)
    items: list[PricingLineInput] = Field(default_factory=list)
    mode: SimulationMode = SimulationMode.FIXED

    @model_validator(mode="after")
    def require_items_or_customer(self) -> "ApplyPromotionsRequest":
        if not self.items and not self.customer_id:
            raise ValueError("Provide either 'items' or 'customer_id' with an active cart.")
        return self


class AppliedPromotionLine(BaseModel):
    """Discount detail for one applied promotion or coupon."""

    promotion_code: str
    coupon_code: str | None = None
    discount_type: str
    discount_value: Decimal
    discount_amount: Decimal
    stackable: bool


class ApplyPromotionsResponse(BaseModel):
    """Deterministic calculation result from PromotionService."""

    mode: SimulationMode
    channel_type: str
    currency: str
    subtotal_amount: Decimal
    discount_amount: Decimal
    net_total_amount: Decimal
    total_cost_amount: Decimal
    net_margin_amount: Decimal
    net_margin_pct: Decimal
    min_margin_floor_pct: Decimal
    margin_violated: bool
    stacking_occurred: bool
    applied_promotions: list[AppliedPromotionLine]
    applied_coupon_codes: list[str]
    cart_updated: bool = False


# --- Cart Service ---


class CartItemInput(BaseModel):
    """Single SKU/product adjustment for cart upsert."""

    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(..., ge=0, le=500)
    proposed_unit_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))


class CartUpsertRequest(BaseModel):
    """Add, update, or replace items in a customer's persisted SQLite cart."""

    customer_id: str = Field(..., min_length=1, max_length=64)
    channel_type: ChannelLiteral = "ecommerce"
    product_id: str | None = Field(default=None, min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=0, le=500)
    proposed_unit_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    items: list[CartItemInput] = Field(default_factory=list)
    replace: bool = False
    mode: SimulationMode = SimulationMode.FIXED

    @model_validator(mode="after")
    def validate_target_items(self) -> "CartUpsertRequest":
        if not self.items and not self.product_id:
            raise ValueError("Provide either 'product_id' or a non-empty 'items' list.")
        return self


class CartItemResponse(BaseModel):
    """Persisted shopping cart line item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    sku: str
    quantity: int
    unit_list_price: Decimal
    unit_selling_price: Decimal
    line_total: Decimal


class CartResponse(BaseModel):
    """Persisted shopping cart state for a customer."""

    id: uuid.UUID | None
    customer_id: uuid.UUID
    customer_handle: str
    store_code: str
    channel_type: str
    currency: str
    status: str
    applied_promotion_codes: list[str]
    applied_coupon_codes: list[str]
    subtotal_amount: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    items: list[CartItemResponse]
    updated_at: datetime | None = None


# --- Order Service ---


class OrderItemInput(BaseModel):
    """Explicit line item for direct checkout without a pre-populated cart."""

    product_id: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(..., ge=1, le=500)
    proposed_unit_price: Decimal | None = Field(default=None, ge=Decimal("0.00"))


class CreateOrderRequest(BaseModel):
    """Checkout order creation request across ecommerce or physical store POS."""

    customer_id: str = Field(..., min_length=1, max_length=64)
    channel_type: ChannelLiteral = "ecommerce"
    store_code: str | None = None
    items: list[OrderItemInput] | None = None
    coupon_codes: list[str] = Field(default_factory=list)
    promotion_codes: list[str] = Field(default_factory=list)
    loyalty_points_to_redeem: int = Field(default=0, ge=0, le=1_000_000)
    mode: SimulationMode = SimulationMode.FIXED
    idempotency_key: str | None = Field(default=None, max_length=120)
    simulation_id: uuid.UUID | None = None
    race_delay_ms: int = Field(default=20, ge=0, le=2000)


class OrderItemResponse(BaseModel):
    """Persisted order line item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    sku: str
    quantity: int
    returned_quantity: int
    unit_cost_price: Decimal
    unit_list_price: Decimal
    unit_paid_price: Decimal
    line_total: Decimal


class OrderResponse(BaseModel):
    """Persisted order details with deterministic financial & simulation diagnostics."""

    id: uuid.UUID
    order_number: str
    customer_id: uuid.UUID
    store_id: uuid.UUID
    channel_type: str
    currency: str
    subtotal_amount: Decimal
    discount_amount: Decimal
    loyalty_discount_amount: Decimal
    total_amount: Decimal
    refunded_amount: Decimal
    applied_promotion_codes: list[str]
    applied_coupon_codes: list[str]
    status: str
    idempotency_key: str | None
    mode: SimulationMode
    net_margin_pct: Decimal
    loyalty_points_earned: int = 0
    loyalty_points_redeemed: int = 0
    oversell_detected: bool = False
    items: list[OrderItemResponse]
    created_at: datetime


# --- Return Service ---


class CreateReturnRequest(BaseModel):
    """Request to initiate and process an item return across channels."""

    order_id: str = Field(..., min_length=1, max_length=64)
    order_item_id: uuid.UUID | None = None
    product_id: str | None = Field(default=None, min_length=1, max_length=64)
    quantity: int = Field(default=1, ge=1, le=500)
    channel_type: ChannelLiteral = "physical_store"
    store_code: str | None = None
    reason: str = Field(default="Customer return", max_length=255)
    restock: bool = True
    simulation_id: uuid.UUID | None = None


class ReturnResponse(BaseModel):
    """Persisted item return summary."""

    id: uuid.UUID
    order_id: uuid.UUID
    order_item_id: uuid.UUID
    return_store_id: uuid.UUID
    channel_type: str
    quantity: int
    reason: str
    restocked: bool
    status: str
    remaining_returnable_quantity: int
    shared_inventory_available_after: int
    created_at: datetime


# --- Refund Service ---


class CreateRefundRequest(BaseModel):
    """Request to process a simulated monetary refund for a completed return."""

    return_id: uuid.UUID
    amount: Decimal | None = Field(default=None, gt=Decimal("0.00"))
    mode: SimulationMode = SimulationMode.FIXED
    idempotency_key: str | None = Field(default=None, max_length=120)
    simulation_id: uuid.UUID | None = None


class RefundResponse(BaseModel):
    """Persisted refund summary including loyalty clawback outcome."""

    id: uuid.UUID
    return_id: uuid.UUID
    order_id: uuid.UUID
    currency: str
    amount: Decimal
    status: str
    idempotency_key: str | None
    mode: SimulationMode
    order_refunded_total: Decimal
    loyalty_points_reversed: int
    loyalty_reversal_skipped: bool
    created_at: datetime


# --- Loyalty Service ---


class LoyaltyAccountResponse(BaseModel):
    """Customer loyalty account balance and tier summary."""

    id: uuid.UUID
    customer_id: uuid.UUID
    customer_handle: str
    account_number: str
    tier: str
    points_balance: int
    lifetime_points_earned: int
    lifetime_points_redeemed: int
    updated_at: datetime


class LoyaltyTransactionResponse(BaseModel):
    """Single immutable loyalty points ledger record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    loyalty_account_id: uuid.UUID
    order_id: uuid.UUID | None
    simulation_id: uuid.UUID | None
    transaction_type: str
    points_delta: int
    balance_after: int
    reason: str
    idempotency_key: str | None
    created_at: datetime
