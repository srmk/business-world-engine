"""Validated shopper population configuration contracts."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

PersonaType = Literal[
    "coupon_stacker",
    "cross_channel_returner",
    "flash_buyer",
    "normal_shopper",
]
ShopperChannel = Literal["ecommerce", "physical_store", "omnichannel"]
BehaviorIntensity = Literal["low", "medium", "high"]

PERSONA_TYPES: tuple[PersonaType, ...] = (
    "coupon_stacker",
    "cross_channel_returner",
    "flash_buyer",
    "normal_shopper",
)


class PersonaPopulationSetting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona_type: PersonaType
    enabled: bool = True
    shopper_count: int = Field(ge=0, le=20)
    behavior_intensity: BehaviorIntensity = "medium"
    preferred_channel: ShopperChannel = "omnichannel"
    shopping_objective: str | None = Field(default=None, min_length=5, max_length=1000)

    @model_validator(mode="after")
    def validate_enabled_count(self) -> "PersonaPopulationSetting":
        if self.enabled != (self.shopper_count > 0):
            raise ValueError(
                "Enabled personas must have shoppers; disabled personas must have zero."
            )
        return self


class ShopperChannelDistribution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ecommerce: int = Field(ge=0, le=20)
    physical_store: int = Field(ge=0, le=20)


class ShopperSimulationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_tool_calls_per_shopper: int = Field(default=8, ge=1, le=30)
    concurrency_level: int = Field(default=5, ge=1, le=20)
    seed: int = 42
    reset_sandbox_state: bool = False


class ShopperPopulationConfiguration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_shoppers: int = Field(default=20, ge=1, le=20)
    personas: list[PersonaPopulationSetting] = Field(..., min_length=4, max_length=4)
    channel_distribution: ShopperChannelDistribution
    simulation_settings: ShopperSimulationSettings = Field(
        default_factory=ShopperSimulationSettings
    )

    @model_validator(mode="after")
    def validate_population_totals(self) -> "ShopperPopulationConfiguration":
        persona_types = [persona.persona_type for persona in self.personas]
        if set(persona_types) != set(PERSONA_TYPES) or len(set(persona_types)) != 4:
            raise ValueError("Exactly one setting is required for each supported persona type.")
        persona_total = sum(persona.shopper_count for persona in self.personas)
        if persona_total != self.total_shoppers:
            raise ValueError("Persona shopper counts must equal total_shoppers.")
        channel_total = (
            self.channel_distribution.ecommerce
            + self.channel_distribution.physical_store
        )
        if channel_total != self.total_shoppers:
            raise ValueError("Channel distribution must equal total_shoppers.")
        return self
