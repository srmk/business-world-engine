"""Validated API contracts for product and shared-inventory management."""

import uuid
from datetime import datetime
from decimal import ROUND_CEILING, Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

_CENT = Decimal("0.01")


class ProductUpsertRequest(BaseModel):
    """Create or update one product and its shared stock position."""

    model_config = ConfigDict(str_strip_whitespace=True)

    sku: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=1, max_length=255)
    category: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=4000)
    cost_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    selling_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    available_stock: int = Field(ge=0, le=2_000_000_000)
    safety_buffer: int = Field(default=0, ge=0, le=2_000_000_000)
    minimum_margin_percent: Decimal = Field(
        ge=0, le=10000, max_digits=8, decimal_places=2
    )
    normal_price_min: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    normal_price_max: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    online_enabled: bool = True
    physical_store_enabled: bool = True

    @model_validator(mode="after")
    def validate_price_policy(self) -> "ProductUpsertRequest":
        if self.normal_price_min > self.normal_price_max:
            raise ValueError("Normal price minimum must not exceed its maximum.")
        if not self.normal_price_min <= self.selling_price <= self.normal_price_max:
            raise ValueError("Selling price must be within the normal price range.")
        required_floor = (
            self.cost_price * (Decimal("1") + self.minimum_margin_percent / Decimal("100"))
        ).quantize(_CENT, rounding=ROUND_CEILING)
        if self.normal_price_min < required_floor:
            raise ValueError(
                "Normal price minimum does not satisfy the minimum permitted margin."
            )
        if not self.online_enabled and not self.physical_store_enabled:
            raise ValueError("Enable at least one sales channel for this product.")
        return self


class ProductManagementItem(BaseModel):
    """Product details joined with the retailer's authoritative shared stock."""

    id: uuid.UUID
    sku: str
    name: str
    category: str
    description: str
    cost_price: Decimal
    selling_price: Decimal
    minimum_margin_percent: Decimal
    normal_price_min: Decimal
    normal_price_max: Decimal
    available_stock: int
    total_stock: int
    reserved_quantity: int
    allocated_quantity: int
    safety_buffer: int
    online_enabled: bool
    physical_store_enabled: bool
    online_available_quantity: int | None
    physical_store_available_quantity: int | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductManagementSummary(BaseModel):
    """Backend-calculated product and stock metrics."""

    total_products: int
    total_stock_units: int
    low_stock_products: int
    out_of_stock_products: int
    inventory_value: Decimal


class ProductCatalogPage(BaseModel):
    """Filtered product collection with pagination and business context."""

    items: list[ProductManagementItem]
    page: int
    page_size: int
    total_items: int
    total_pages: int
    categories: list[str]
    retailer_name: str
    currency: str
    shared_inventory_enabled: bool
    summary: ProductManagementSummary


class InventoryMovementSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    movement_type: str
    quantity_delta: int
    quantity_before: int
    quantity_after: int
    source: str
    reference: str | None
    created_at: datetime


class ProductSaleSummary(BaseModel):
    order_id: uuid.UUID
    order_number: str
    channel_type: str
    status: str
    quantity: int
    unit_paid_price: Decimal
    created_at: datetime


class ProductReservationSummary(BaseModel):
    quantity: int
    channel_type: str
    status: str
    created_at: datetime


class ProductActivityResponse(BaseModel):
    """Persisted stock movements and order history for a product."""

    movements: list[InventoryMovementSummary]
    recent_sales: list[ProductSaleSummary]
    current_reserved_quantity: int
    reservation_history_available: bool = False
    recent_reservations: list[ProductReservationSummary] = Field(default_factory=list)


class ProductImportResult(BaseModel):
    created_count: int
    updated_count: int
