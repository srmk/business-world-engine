"""Pydantic schemas for UrbanStyle retailer, stores, products, shared inventory, and campaigns."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class StoreSummary(BaseModel):
    """Retail ecommerce website or physical store channel."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    channel_type: str
    city: str | None
    state: str | None
    country: str
    timezone: str
    is_active: bool


class RetailerSummary(BaseModel):
    """Retailer profile with configured omnichannel stores."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    industry: str
    currency: str
    shared_inventory_enabled: bool
    ecommerce_count: int
    physical_store_count: int
    status: str
    created_at: datetime
    stores: list[StoreSummary]


class ProductSummary(BaseModel):
    """Fashion product with INR price bounds, inventory, and loyalty eligibility."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sku: str
    name: str
    category: str
    description: str
    cost_price: Decimal
    normal_selling_price: Decimal
    minimum_permitted_price: Decimal
    maximum_permitted_price: Decimal
    current_selling_price: Decimal
    available_inventory: int
    loyalty_eligible: bool
    is_active: bool


class SharedInventoryItem(BaseModel):
    """Shared omnichannel inventory record accessible to online and physical channels."""

    id: uuid.UUID
    product_id: uuid.UUID
    sku: str
    product_name: str
    category: str
    channel_scope: str
    is_shared_pool: bool
    online_enabled: bool
    physical_store_enabled: bool
    total_quantity: int
    reserved_quantity: int
    allocated_quantity: int
    safety_buffer: int
    available_quantity: int
    updated_at: datetime


class CampaignRuleSummary(BaseModel):
    """Structured campaign policy rule."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_code: str
    rule_type: str
    description: str
    rule_config: dict[str, Any]
    priority: int
    is_active: bool


class CampaignSummary(BaseModel):
    """Promotional campaign and attached rules."""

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
    rules: list[CampaignRuleSummary]
