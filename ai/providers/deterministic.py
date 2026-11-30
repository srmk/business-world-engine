"""Deterministic seeded fixture provider for reproducible offline/test persona generation."""

import json
import random
from decimal import Decimal
from typing import Any

from ai.providers.base import AIProvider, AIProviderResponse
from ai.schemas.persona import PersonaCategory

_CATEGORY_FIXTURES: dict[PersonaCategory, dict[str, Any]] = {
    "promotion_sensitive": {
        "name_prefix": "Deal Hunter",
        "summary": (
            "Waits for promotional price drops and optimizes cart thresholds before checkout."
        ),
        "behavioral_traits": {
            "purchase_frequency": "medium",
            "price_sensitivity": "0.92",
            "coupon_usage": "aggressive",
            "impulse_buying": "0.35",
            "loyalty_usage": "normal",
            "return_tendency": "0.15",
            "channel_preference": "online_only",
            "shopping_time_preference": "peak_flash_sale",
            "concurrency_aggression": 3,
        },
        "intended_behaviors": [
            "Browse promotional items and evaluate net discount before adding to cart",
            "Test threshold promotions across online storefront prices",
        ],
        "allowed_action_hints": ["browse_products", "view_product", "add_to_cart", "checkout"],
    },
    "coupon_stacking": {
        "name_prefix": "Coupon Stacker",
        "summary": "Attempts to apply multiple coupons alongside active campaign promotions.",
        "behavioral_traits": {
            "purchase_frequency": "medium",
            "price_sensitivity": "0.95",
            "coupon_usage": "adversarial",
            "impulse_buying": "0.20",
            "loyalty_usage": "maximizer",
            "return_tendency": "0.25",
            "channel_preference": "omnichannel",
            "shopping_time_preference": "peak_flash_sale",
            "concurrency_aggression": 4,
        },
        "intended_behaviors": [
            "Apply multiple promotional coupon codes sequentially to one cart",
            "Combine coupon discount with loyalty points redemption to test floor price",
        ],
        "allowed_action_hints": [
            "browse_products",
            "add_to_cart",
            "apply_coupon",
            "redeem_points",
            "checkout",
        ],
    },
    "repeated_coupon_redemption": {
        "name_prefix": "Repeat Coupon Attacker",
        "summary": "Submits repeated single-use coupon redemptions concurrently and across orders.",
        "behavioral_traits": {
            "purchase_frequency": "high",
            "price_sensitivity": "0.90",
            "coupon_usage": "adversarial",
            "impulse_buying": "0.10",
            "loyalty_usage": "normal",
            "return_tendency": "0.10",
            "channel_preference": "online_only",
            "shopping_time_preference": "concurrent_burst",
            "concurrency_aggression": 8,
        },
        "intended_behaviors": [
            "Attempt redeeming a single-use coupon twice in parallel checkouts",
            "Retry expired or customer-limited coupon codes across orders",
        ],
        "allowed_action_hints": ["add_to_cart", "apply_coupon", "checkout"],
    },
    "high_frequency_checkout": {
        "name_prefix": "Burst Checkout Actor",
        "summary": "Sends rapid duplicate and back-to-back checkout commands to test idempotency.",
        "behavioral_traits": {
            "purchase_frequency": "burst",
            "price_sensitivity": "0.40",
            "coupon_usage": "occasional",
            "impulse_buying": "0.70",
            "loyalty_usage": "normal",
            "return_tendency": "0.10",
            "channel_preference": "online_only",
            "shopping_time_preference": "concurrent_burst",
            "concurrency_aggression": 9,
        },
        "intended_behaviors": [
            "Submit repeated checkout requests with identical idempotency keys",
            "Trigger rapid reservation and checkout sequences under high load",
        ],
        "allowed_action_hints": ["add_to_cart", "reserve_stock", "checkout", "cancel_order"],
    },
    "cross_channel_shopper": {
        "name_prefix": "Omnichannel Arbitrageur",
        "summary": (
            "Compares online and POS channel pricing, stock buffers, and fulfillment policies."
        ),
        "behavioral_traits": {
            "purchase_frequency": "medium",
            "price_sensitivity": "0.75",
            "coupon_usage": "aggressive",
            "impulse_buying": "0.45",
            "loyalty_usage": "maximizer",
            "return_tendency": "0.30",
            "channel_preference": "channel_arbitrage",
            "shopping_time_preference": "business_hours",
            "concurrency_aggression": 5,
        },
        "intended_behaviors": [
            "Reserve online stock then attempt POS checkout at the same store location",
            "Purchase online and initiate cross-channel return at physical POS",
        ],
        "allowed_action_hints": [
            "browse_products",
            "add_to_cart",
            "reserve_stock",
            "checkout",
            "initiate_return",
        ],
    },
    "last_item_competitor": {
        "name_prefix": "Last-Unit Contender",
        "summary": (
            "Competes simultaneously against other shoppers for the final remaining SKU unit."
        ),
        "behavioral_traits": {
            "purchase_frequency": "burst",
            "price_sensitivity": "0.50",
            "coupon_usage": "none",
            "impulse_buying": "0.95",
            "loyalty_usage": "none",
            "return_tendency": "0.05",
            "channel_preference": "omnichannel",
            "shopping_time_preference": "concurrent_burst",
            "concurrency_aggression": 10,
        },
        "intended_behaviors": [
            "Attempt simultaneous checkout when available-to-sell quantity equals one",
            "Verify atomic inventory locking prevents overselling the final unit",
        ],
        "allowed_action_hints": ["view_product", "add_to_cart", "reserve_stock", "checkout"],
    },
    "return_refund_abuse": {
        "name_prefix": "Refund Exploiter",
        "summary": (
            "Tests return quantity limits, duplicate refunds, and discounted return payouts."
        ),
        "behavioral_traits": {
            "purchase_frequency": "medium",
            "price_sensitivity": "0.80",
            "coupon_usage": "aggressive",
            "impulse_buying": "0.30",
            "loyalty_usage": "normal",
            "return_tendency": "0.95",
            "channel_preference": "omnichannel",
            "shopping_time_preference": "business_hours",
            "concurrency_aggression": 6,
        },
        "intended_behaviors": [
            "Initiate duplicate refund requests for a single returned item",
            "Attempt returning more units than purchased or claiming full list-price refund",
        ],
        "allowed_action_hints": [
            "add_to_cart",
            "apply_coupon",
            "checkout",
            "initiate_return",
            "issue_refund",
        ],
    },
    "loyalty_exploitation": {
        "name_prefix": "Loyalty Arbitrageur",
        "summary": (
            "Earns and redeems loyalty points then initiates returns to test point reversal."
        ),
        "behavioral_traits": {
            "purchase_frequency": "high",
            "price_sensitivity": "0.70",
            "coupon_usage": "aggressive",
            "impulse_buying": "0.40",
            "loyalty_usage": "exploitative",
            "return_tendency": "0.85",
            "channel_preference": "omnichannel",
            "shopping_time_preference": "off_peak",
            "concurrency_aggression": 5,
        },
        "intended_behaviors": [
            "Complete purchase to earn loyalty points and immediately redeem on second order",
            "Initiate partial or full return on original order to test point reversal consistency",
        ],
        "allowed_action_hints": [
            "add_to_cart",
            "checkout",
            "earn_points",
            "redeem_points",
            "initiate_return",
            "reverse_points",
        ],
    },
    "baseline_normal": {
        "name_prefix": "Everyday Shopper",
        "summary": (
            "Standard omnichannel customer performing normal product discovery and checkout."
        ),
        "behavioral_traits": {
            "purchase_frequency": "low",
            "price_sensitivity": "0.45",
            "coupon_usage": "occasional",
            "impulse_buying": "0.50",
            "loyalty_usage": "normal",
            "return_tendency": "0.10",
            "channel_preference": "omnichannel",
            "shopping_time_preference": "business_hours",
            "concurrency_aggression": 1,
        },
        "intended_behaviors": [
            "Browse catalog, add single item to cart, and complete normal checkout",
        ],
        "allowed_action_hints": ["browse_products", "view_product", "add_to_cart", "checkout"],
    },
}


class DeterministicFixtureProvider(AIProvider):
    """Generates seeded, reproducible persona JSON without calling external LLM APIs."""

    def __init__(self, categories: list[PersonaCategory], count: int, seed: int) -> None:
        self._categories = categories
        self._count = count
        self._seed = seed

    @property
    def provider_name(self) -> str:
        return "deterministic_fixture"

    @property
    def model_name(self) -> str:
        return "fixture-v1"

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 2000,
    ) -> AIProviderResponse:
        del system_prompt, user_prompt, max_tokens
        rng = random.Random(self._seed)  # noqa: S311
        personas: list[dict[str, Any]] = []

        for idx in range(self._count):
            category = self._categories[idx % len(self._categories)]
            template = _CATEGORY_FIXTURES[category]
            traits = dict(template["behavioral_traits"])

            # Deterministic small variation bounded cleanly to [0.00, 1.00]
            jitter = Decimal(str(rng.choice(["-0.03", "0.00", "0.03"])))
            for score_key in ("price_sensitivity", "impulse_buying", "return_tendency"):
                val = Decimal(traits[score_key]) + jitter
                bounded = max(Decimal("0.00"), min(Decimal("1.00"), val))
                traits[score_key] = f"{bounded:.2f}"

            variant_tag = rng.randint(100, 999)
            personas.append(
                {
                    "name": f"{template['name_prefix']} #{idx + 1}-{variant_tag}",
                    "category": category,
                    "summary": template["summary"],
                    "behavioral_traits": traits,
                    "intended_behaviors": list(template["intended_behaviors"]),
                    "allowed_action_hints": list(template["allowed_action_hints"]),
                    "demographics": {"segment_label": f"synthetic-{category}"},
                }
            )

        return AIProviderResponse(
            raw_text=json.dumps({"personas": personas}),
            provider=self.provider_name,
            model_name=self.model_name,
            usage={"seed": self._seed, "count": len(personas)},
        )
