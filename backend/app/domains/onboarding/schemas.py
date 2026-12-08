"""Typed contracts for retailer onboarding state and configuration."""

import uuid
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

ChannelKey = Literal["ecommerce", "physical_retail", "pos", "mobile_app", "marketplace"]
InventoryModel = Literal["shared", "separate", "warehouse", "multiple_stores"]
IntegrationKey = Literal[
    "ecommerce_platform",
    "pos_system",
    "inventory_management",
    "promotion_pricing",
    "customer_loyalty",
    "returns_refunds",
]
IntegrationState = Literal["connected", "demo_connected", "not_connected", "requires_configuration"]


class OnboardingConfiguration(BaseModel):
    """Draft-compatible configuration; required fields are checked on completion."""

    model_config = ConfigDict(extra="forbid")

    business_name: str | None = Field(default=None, min_length=2, max_length=255)
    industry: str | None = Field(default=None, min_length=2, max_length=120)
    country: str | None = Field(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    business_description: str | None = Field(default=None, min_length=1, max_length=1000)
    physical_store_count: int | None = Field(default=None, ge=0, le=500)
    ecommerce_website_url: str | None = Field(default=None, max_length=500)
    selected_channels: list[ChannelKey] = Field(default_factory=list, max_length=5)
    inventory_model: InventoryModel | None = None

    @field_validator("business_name", "industry", "business_description")
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("country", "currency")
    @classmethod
    def uppercase_codes(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None

    @field_validator("ecommerce_website_url")
    @classmethod
    def validate_website(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Website must be a valid http:// or https:// URL.")
        return cleaned

    @field_validator("selected_channels")
    @classmethod
    def unique_channels(cls, value: list[ChannelKey]) -> list[ChannelKey]:
        if len(set(value)) != len(value):
            raise ValueError("Sales channels must not contain duplicates.")
        return value


class OnboardingDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    configuration: OnboardingConfiguration


class OnboardingCompleteRequest(OnboardingDraftRequest):
    pass


class IntegrationSetupStatus(BaseModel):
    key: IntegrationKey
    label: str
    state: IntegrationState
    detail: str


class OnboardingStateResponse(BaseModel):
    status: Literal["not_started", "draft", "completed"]
    configuration: OnboardingConfiguration
    integration_systems: list[IntegrationSetupStatus]
    retailer_id: uuid.UUID | None = None
    retailer_name: str | None = None
