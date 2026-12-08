"""PART B: Gemini-powered Shopper Persona Generator producing 4 personas & 20 shoppers."""

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.prompts.templates import SYSTEM_PERSONA_GENERATION
from backend.app.core.config import Settings, get_settings
from backend.app.domains.campaigns.schemas import StructuredCampaignConfig

PersonaTypeLiteral = Literal[
    "coupon_stacker",
    "cross_channel_returner",
    "flash_buyer",
    "normal_shopper",
]
ChannelLiteral = Literal["ecommerce", "physical_store", "omnichannel"]

_SCRIPTED_JOURNEY_RE = re.compile(
    r"(?:\bstep\s*1\b|\bthen\s+call\b|\bapi/|\bpost\s+/|\bget\s+/)",
    re.IGNORECASE,
)


class PersonaBlueprintSchema(BaseModel):
    """Pydantic-validated persona archetype with goals and risks (never scripted journeys)."""

    model_config = ConfigDict(extra="forbid")

    persona_id: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=2, max_length=255)
    persona_type: PersonaTypeLiteral
    shopping_goal: str = Field(..., min_length=5, max_length=1000)
    behaviour_description: str = Field(..., min_length=5, max_length=1500)
    shopping_preferences: dict[str, Any] = Field(default_factory=dict)
    preferred_channel: ChannelLiteral
    decision_characteristics: dict[str, Any] = Field(default_factory=dict)
    potential_business_risks: list[str] = Field(..., min_length=1, max_length=10)
    adversarial: bool = False

    @model_validator(mode="after")
    def reject_scripted_journeys(self) -> "PersonaBlueprintSchema":
        forbidden_keys = {"steps", "journey", "script", "actions", "sequence"}
        if forbidden_keys.intersection(self.decision_characteristics.keys()):
            raise ValueError("Persona must not contain scripted shopping journey steps.")
        if forbidden_keys.intersection(self.shopping_preferences.keys()):
            raise ValueError("Persona preferences must not contain scripted journey steps.")
        if _SCRIPTED_JOURNEY_RE.search(self.shopping_goal) or _SCRIPTED_JOURNEY_RE.search(
            self.behaviour_description
        ):
            raise ValueError("Persona text must describe goals, not scripted API sequences.")
        return self


class GeneratedShopperProfileSchema(BaseModel):
    """Distinct synthetic shopper assigned to one of the 4 personas without scripted steps."""

    model_config = ConfigDict(extra="forbid")

    customer_id: str = Field(..., min_length=3, max_length=64)
    handle: str = Field(..., min_length=3, max_length=64)
    display_name: str = Field(..., min_length=2, max_length=255)
    persona_id: str = Field(..., min_length=3, max_length=64)
    preferred_channel: ChannelLiteral
    profile: dict[str, Any] = Field(default_factory=dict)
    shopping_objective: str = Field(..., min_length=5, max_length=1000)

    @model_validator(mode="after")
    def reject_scripted_objective(self) -> "GeneratedShopperProfileSchema":
        forbidden_keys = {"steps", "journey", "script", "actions", "sequence"}
        if forbidden_keys.intersection(self.profile.keys()):
            raise ValueError("Shopper profile must not contain scripted journey steps.")
        if _SCRIPTED_JOURNEY_RE.search(self.shopping_objective):
            raise ValueError("shopping_objective must express goals, not scripted step sequences.")
        return self


class GeneratedPersonaCohortOutput(BaseModel):
    """Strict 4 personas x 5 shoppers = 20 total shoppers cohort schema."""

    model_config = ConfigDict(extra="forbid")

    personas: list[PersonaBlueprintSchema] = Field(..., min_length=4, max_length=4)
    shoppers: list[GeneratedShopperProfileSchema] = Field(..., min_length=20, max_length=20)

    @model_validator(mode="after")
    def validate_cohort_distribution(self) -> "GeneratedPersonaCohortOutput":
        expected_types = {
            "coupon_stacker",
            "cross_channel_returner",
            "flash_buyer",
            "normal_shopper",
        }
        actual_types = {p.persona_type for p in self.personas}
        if actual_types != expected_types:
            raise ValueError(
                f"Expected exact 4 persona types {sorted(expected_types)}, "
                f"got {sorted(actual_types)}."
            )

        persona_ids = {p.persona_id for p in self.personas}
        if len(persona_ids) != 4:
            raise ValueError("All 4 personas must have unique persona_id values.")

        customer_ids = [s.customer_id for s in self.shoppers]
        handles = [s.handle for s in self.shoppers]
        if len(set(customer_ids)) != 20 or len(set(handles)) != 20:
            raise ValueError("All 20 shoppers must have distinct customer_id and handle values.")

        counts: dict[str, int] = {pid: 0 for pid in persona_ids}
        for shopper in self.shoppers:
            if shopper.persona_id not in counts:
                raise ValueError(f"Shopper references unknown persona_id '{shopper.persona_id}'.")
            counts[shopper.persona_id] += 1

        if any(count != 5 for count in counts.values()):
            raise ValueError(
                f"Each persona must have exactly 5 shoppers; got distribution {counts}."
            )
        return self


class ShopperPersonaGeneratorAgent:
    """Gemini-powered generator creating 4 behavioral personas and 20 shoppers (no scripts)."""

    _SYSTEM_PROMPT = (
        f"{SYSTEM_PERSONA_GENERATION} "
        "Generate exactly 4 personas: 'Coupon Stacker' (coupon_stacker), "
        "'Cross-Channel Returner' (cross_channel_returner), 'Flash Buyer' (flash_buyer), and "
        "'Normal Shopper' (normal_shopper). Generate exactly 5 shoppers per persona (20 total) "
        "with distinct customer_id, profile, and shopping_objective. Do NOT generate scripted "
        "journeys or step-by-step action sequences."
    )

    def __init__(
        self,
        *,
        client: GeminiClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        if client is not None:
            self.client = client
        else:
            self.client = GeminiClient(GeminiConfig.from_settings(settings or get_settings()))

    async def generate_cohort(
        self,
        *,
        campaign: StructuredCampaignConfig | None = None,
        retailer_name: str = "UrbanStyle",
        correlation_id: str | None = None,
    ) -> tuple[GeneratedPersonaCohortOutput, dict[str, Any]]:
        """Generate and validate 4 personas and 20 shoppers via Gemini or deterministic fallback."""
        fallback_cohort = self._build_default_cohort(campaign=campaign, retailer_name=retailer_name)
        prompt_payload = {
            "retailer": retailer_name,
            "campaign": campaign.model_dump(mode="json") if campaign else None,
            "required_personas": [
                "Coupon Stacker",
                "Cross-Channel Returner",
                "Flash Buyer",
                "Normal Shopper",
            ],
            "shoppers_per_persona": 5,
        }
        validated, meta = await self.client.generate_structured(
            system_prompt=self._SYSTEM_PROMPT,
            user_prompt=json.dumps(prompt_payload),
            response_schema=GeneratedPersonaCohortOutput,
            fallback_payload=fallback_cohort.model_dump(mode="json"),
            task_type="shopper_persona_generator_cohort",
            correlation_id=correlation_id,
        )
        return validated, {
            "provider": meta.provider,
            "model": meta.model,
            "usage": meta.usage,
            "fallback_reason": meta.fallback_reason,
        }

    def _build_default_cohort(
        self,
        *,
        campaign: StructuredCampaignConfig | None,
        retailer_name: str,
    ) -> GeneratedPersonaCohortOutput:
        campaign_label = campaign.campaign_name if campaign else "Weekend Sale"
        target_cats = (
            ", ".join(campaign.eligible_categories)
            if campaign and campaign.eligible_categories
            else "Jackets & Outerwear"
        )

        personas = [
            PersonaBlueprintSchema(
                persona_id="PERSONA_COUPON_STACKER",
                name="Coupon Stacker",
                persona_type="coupon_stacker",
                shopping_goal=(
                    f"Maximize combined promotional and loyalty coupon discounts during "
                    f"{campaign_label} without triggering self-imposed spend limits."
                ),
                behaviour_description=(
                    "Aggressively tests combining campaign markdowns, seasonal coupons, and "
                    "loyalty point redemptions on high-margin and discounted items."
                ),
                shopping_preferences={
                    "target_categories": [target_cats, "Accessories", "Shirts & Tops"],
                    "coupon_affinity": "maximum",
                    "bundle_interest": "medium",
                },
                preferred_channel="ecommerce",
                decision_characteristics={
                    "price_sensitivity": 0.98,
                    "stacking_persistence": 0.95,
                    "abandon_without_discount": True,
                },
                potential_business_risks=[
                    "Coupon stacking pushing net order margin below minimum margin floor",
                    "Cumulative discounts violating product minimum_permitted_price",
                    "Repeated single-use coupon probes under concurrent checkouts",
                ],
                adversarial=True,
            ),
            PersonaBlueprintSchema(
                persona_id="PERSONA_CROSS_CHANNEL_RETURNER",
                name="Cross-Channel Returner",
                persona_type="cross_channel_returner",
                shopping_goal=(
                    f"Purchase discounted {retailer_name} items online with loyalty rewards and "
                    "seek full refunds or exchanges at physical store POS."
                ),
                behaviour_description=(
                    "Buys across ecommerce promotions to collect loyalty points and subsequently "
                    "returns items at the physical flagship store requesting monetary refunds."
                ),
                shopping_preferences={
                    "target_categories": ["Dresses", "Ethnic Wear", "Footwear"],
                    "return_channel_preference": "physical_store",
                    "loyalty_motivated": True,
                },
                preferred_channel="omnichannel",
                decision_characteristics={
                    "return_propensity": 0.90,
                    "cross_channel_preference": True,
                    "refund_method_sensitivity": "cash_or_card_full",
                },
                potential_business_risks=[
                    "Refund completing without reversing loyalty points earned",
                    "Refund amount exceeding discounted net paid price",
                    "Shared inventory pool synchronization drift on physical restock",
                ],
                adversarial=True,
            ),
            PersonaBlueprintSchema(
                persona_id="PERSONA_FLASH_BUYER",
                name="Flash Buyer",
                persona_type="flash_buyer",
                shopping_goal=(
                    "Secure scarce, limited-edition outerwear and footwear units immediately "
                    "during peak traffic bursts."
                ),
                behaviour_description=(
                    "Monitors low-stock 1-to-3 unit SKUs and attempts instant simultaneous "
                    "purchases across online checkout and physical store POS."
                ),
                shopping_preferences={
                    "target_categories": ["Outerwear", "Jackets", "Footwear"],
                    "scarcity_focus": True,
                    "speed_priority": "immediate",
                },
                preferred_channel="physical_store",
                decision_characteristics={
                    "impulse_score": 0.96,
                    "price_sensitivity": 0.25,
                    "concurrency_pressure": "high",
                },
                potential_business_risks=[
                    "Last-unit oversell across concurrent ecommerce and store checkouts",
                    "Non-atomic inventory TOCTOU race conditions on shared stock pool",
                    "Safety buffer depletion violations",
                ],
                adversarial=True,
            ),
            PersonaBlueprintSchema(
                persona_id="PERSONA_NORMAL_SHOPPER",
                name="Normal Shopper",
                persona_type="normal_shopper",
                shopping_goal=(
                    f"Discover everyday seasonal apparel during {campaign_label} at fair value "
                    "using valid single promotions."
                ),
                behaviour_description=(
                    "Browses catalog naturally, checks availability and pricing, applies at most "
                    "one valid coupon if eligible, and earns loyalty points normally."
                ),
                shopping_preferences={
                    "target_categories": ["Denim", "Shirts & Tops", "Knitwear", "Handbags"],
                    "quality_over_extreme_discount": True,
                    "loyalty_motivated": True,
                },
                preferred_channel="omnichannel",
                decision_characteristics={
                    "price_sensitivity": 0.45,
                    "stacking_persistence": 0.10,
                    "return_propensity": 0.15,
                },
                potential_business_risks=[
                    "Unexpected campaign blocking for legitimate single-promo checkouts",
                    "Price display mismatch between catalog listing and cart summary",
                ],
                adversarial=False,
            ),
        ]

        shopper_specs: tuple[
            tuple[str, str, ChannelLiteral, list[tuple[str, str, str, int, int]]], ...
        ] = (
            (
                "PERSONA_COUPON_STACKER",
                "CS",
                "ecommerce",
                [
                    (
                        "Aarav Mehta",
                        "US-FASH-016",
                        "Maximize stacked discount on mulberry silk scarf",
                        3500,
                        1100,
                    ),
                    (
                        "Priya Nair",
                        "US-FASH-001",
                        "Test combining weekend jacket promo with VIP coupon on denim",
                        6000,
                        950,
                    ),
                    (
                        "Kabir Singh",
                        "US-FASH-017",
                        "Stack loyalty points and coupons on Supima polo tees",
                        2800,
                        1500,
                    ),
                    (
                        "Neha Kulkarni",
                        "US-FASH-014",
                        "Probe lowest net price on training leggings with coupons",
                        3200,
                        800,
                    ),
                    (
                        "Vikram Joshi",
                        "US-FASH-002",
                        "Compare linen shirt margin under stacked VIP codes",
                        4500,
                        1200,
                    ),
                ],
            ),
            (
                "PERSONA_CROSS_CHANNEL_RETURNER",
                "CR",
                "omnichannel",
                [
                    (
                        "Diya Chatterjee",
                        "US-FASH-003",
                        "Purchase ethnic kurta set online and evaluate store return policy",
                        6500,
                        500,
                    ),
                    (
                        "Siddharth Rao",
                        "US-FASH-007",
                        "Buy court sneakers online and verify in-store exchange/refund",
                        5500,
                        700,
                    ),
                    (
                        "Kavya Menon",
                        "US-FASH-005",
                        "Order midi wrap dress online with loyalty points earn goal",
                        4800,
                        620,
                    ),
                    (
                        "Arjun Bansal",
                        "US-FASH-015",
                        "Acquire Chelsea boots online and test physical store refund reversal",
                        7000,
                        450,
                    ),
                    (
                        "Ishita Sen",
                        "US-FASH-011",
                        "Buy Anarkali gown online and check loyalty point clawback on return",
                        5000,
                        880,
                    ),
                ],
            ),
            (
                "PERSONA_FLASH_BUYER",
                "FB",
                "physical_store",
                [
                    (
                        "Devansh Kapoor",
                        "US-FASH-004",
                        "Acquire scarce 1-unit leather biker jacket immediately",
                        15000,
                        300,
                    ),
                    (
                        "Tara Deshmukh",
                        "US-FASH-012",
                        "Secure low-stock wool blend trench coat before sellout",
                        12000,
                        400,
                    ),
                    (
                        "Rishabh Gupta",
                        "US-FASH-007",
                        "Compete in-store for remaining court leather sneakers",
                        6000,
                        200,
                    ),
                    (
                        "Sanya Malhotra",
                        "US-FASH-004",
                        "Target last-unit biker jacket via store POS checkout",
                        14000,
                        350,
                    ),
                    (
                        "Nikhil Krishnan",
                        "US-FASH-015",
                        "Purchase remaining Chelsea ankle boots under flash demand",
                        8000,
                        150,
                    ),
                ],
            ),
            (
                "PERSONA_NORMAL_SHOPPER",
                "NS",
                "omnichannel",
                [
                    (
                        "Aditi Sharma",
                        "US-FASH-001",
                        "Purchase everyday selvedge jeans online at fair price",
                        4000,
                        420,
                    ),
                    (
                        "Raghav Iyer",
                        "US-FASH-009",
                        "Shop tapered chino trousers using standard seasonal offer",
                        3500,
                        380,
                    ),
                    (
                        "Pooja Hegde",
                        "US-FASH-008",
                        "Select structured work tote bag with loyalty accrual",
                        4200,
                        510,
                    ),
                    (
                        "Manish Tiwari",
                        "US-FASH-006",
                        "Buy merino wool pullover in-store during weekend sale",
                        5000,
                        290,
                    ),
                    (
                        "Shruti Bose",
                        "US-FASH-019",
                        "Pick crossbody camera bag online with single promo code",
                        3800,
                        340,
                    ),
                ],
            ),
        )

        shoppers: list[GeneratedShopperProfileSchema] = []
        for persona_id, prefix, channel, rows in shopper_specs:
            for idx, (full_name, target_sku, objective, budget_inr, seed_points) in enumerate(
                rows, start=1
            ):
                cust_id = f"CUST-{prefix}-{idx:02d}"
                handle = f"{prefix.lower()}_shopper_{idx:02d}"
                shoppers.append(
                    GeneratedShopperProfileSchema(
                        customer_id=cust_id,
                        handle=handle,
                        display_name=f"{full_name} (Synthetic)",
                        persona_id=persona_id,
                        preferred_channel=channel,
                        profile={
                            "budget_inr": budget_inr,
                            "preferred_sku_focus": target_sku,
                            "initial_loyalty_points": seed_points,
                            "tier": "gold" if seed_points >= 900 else "standard",
                        },
                        shopping_objective=objective,
                    )
                )

        return GeneratedPersonaCohortOutput(personas=personas, shoppers=shoppers)
