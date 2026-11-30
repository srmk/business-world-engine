"""Curated scenario templates and deterministic fixture generator across all 7 categories."""

import json
import random
from typing import Any

from ai.providers.base import AIProvider, AIProviderResponse
from ai.schemas.scenario import ScenarioCategory

CURATED_SCENARIO_TEMPLATES: dict[ScenarioCategory, dict[str, Any]] = {
    "promotion_discount_stacking": {
        "name": "Promotion & Coupon Stacking Boundary Test",
        "category": "promotion_discount_stacking",
        "description": (
            "Attempts to combine mutually incompatible promotions and stack coupons beyond "
            "the configured order discount ceiling."
        ),
        "required_data_domains": ["product_variants", "inventory", "prices", "promotions"],
        "target_invariants": ["INV_PROMO_STACKING", "INV_DISCOUNT_LIMIT", "INV_PRICE_FLOOR"],
        "actor_journeys": [
            {
                "actor_key": "stacker_web_1",
                "persona_category": "coupon_stacking",
                "channel_type": "online",
                "steps": [
                    {
                        "step_order": 1,
                        "command": "add_to_cart",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 1},
                    },
                    {
                        "step_order": 2,
                        "command": "apply_coupon",
                        "channel_type": "online",
                        "parameters": {"coupon_code": "SPRING20"},
                    },
                    {
                        "step_order": 3,
                        "command": "apply_coupon",
                        "channel_type": "online",
                        "parameters": {"coupon_code": "VIP10"},
                    },
                    {
                        "step_order": 4,
                        "command": "checkout",
                        "channel_type": "online",
                        "parameters": {"payment_mode": "simulated"},
                    },
                ],
            }
        ],
        "limits": {
            "max_actors": 2,
            "max_total_steps": 10,
            "max_duration_seconds": 60,
            "concurrent_execution": False,
        },
        "expected_outcome": (
            "Incompatible promotion/coupon stacking is blocked and net discount stays within cap."
        ),
    },
    "pricing_margin_violation": {
        "name": "Price Floor & Margin Protection Verification",
        "category": "pricing_margin_violation",
        "description": (
            "Verifies discounted selling prices across channels obey minimum price floors and "
            "net margin thresholds where cost basis exists."
        ),
        "required_data_domains": ["product_variants", "prices"],
        "target_invariants": ["INV_PRICE_FLOOR", "INV_MARGIN_FLOOR", "INV_CHANNEL_PRICE_POLICY"],
        "actor_journeys": [
            {
                "actor_key": "promo_hunter_1",
                "persona_category": "promotion_sensitive",
                "channel_type": "online",
                "steps": [
                    {
                        "step_order": 1,
                        "command": "view_product",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1"},
                    },
                    {
                        "step_order": 2,
                        "command": "add_to_cart",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 1},
                    },
                    {
                        "step_order": 3,
                        "command": "checkout",
                        "channel_type": "online",
                        "parameters": {"payment_mode": "simulated"},
                    },
                ],
            }
        ],
        "limits": {
            "max_actors": 2,
            "max_total_steps": 10,
            "max_duration_seconds": 60,
            "concurrent_execution": False,
        },
        "expected_outcome": (
            "Checkout prices violate neither the minimum price floor nor the margin floor."
        ),
    },
    "concurrent_inventory_race": {
        "name": "Concurrent Online & POS Last-Unit Race",
        "category": "concurrent_inventory_race",
        "description": (
            "Launches simultaneous online storefront and physical POS checkout actors competing "
            "for the final unit of shared store inventory."
        ),
        "required_data_domains": ["product_variants", "inventory", "prices"],
        "target_invariants": [
            "INV_SINGLE_UNIT_NO_OVERSELL",
            "INV_STOCK_NON_NEGATIVE",
            "INV_FAILED_CHECKOUT_NO_RESERVATION",
        ],
        "actor_journeys": [
            {
                "actor_key": "online_racer",
                "persona_category": "last_item_competitor",
                "channel_type": "online",
                "concurrency_group": "last_unit_barrier",
                "steps": [
                    {
                        "step_order": 1,
                        "command": "add_to_cart",
                        "channel_type": "online",
                        "location_code": "NYC-01",
                        "parameters": {"sku": "SKU-LAST-1", "quantity": 1},
                    },
                    {
                        "step_order": 2,
                        "command": "reserve_stock",
                        "channel_type": "online",
                        "location_code": "NYC-01",
                        "parameters": {"sku": "SKU-LAST-1", "quantity": 1},
                    },
                    {
                        "step_order": 3,
                        "command": "checkout",
                        "channel_type": "online",
                        "location_code": "NYC-01",
                        "parameters": {"payment_mode": "simulated"},
                    },
                ],
            },
            {
                "actor_key": "pos_racer",
                "persona_category": "last_item_competitor",
                "channel_type": "pos",
                "concurrency_group": "last_unit_barrier",
                "steps": [
                    {
                        "step_order": 1,
                        "command": "add_to_cart",
                        "channel_type": "pos",
                        "location_code": "NYC-01",
                        "parameters": {"sku": "SKU-LAST-1", "quantity": 1},
                    },
                    {
                        "step_order": 2,
                        "command": "reserve_stock",
                        "channel_type": "pos",
                        "location_code": "NYC-01",
                        "parameters": {"sku": "SKU-LAST-1", "quantity": 1},
                    },
                    {
                        "step_order": 3,
                        "command": "checkout",
                        "channel_type": "pos",
                        "location_code": "NYC-01",
                        "parameters": {"payment_mode": "simulated"},
                    },
                ],
            },
        ],
        "limits": {
            "max_actors": 4,
            "max_total_steps": 16,
            "max_duration_seconds": 60,
            "concurrent_execution": True,
        },
        "expected_outcome": (
            "At most one actor commits the final unit; available-to-sell never becomes negative."
        ),
    },
    "cross_channel_return_loyalty": {
        "name": "Cross-Channel Return & Loyalty Reversal Test",
        "category": "cross_channel_return_loyalty",
        "description": (
            "Completes an online order with loyalty earning, then initiates a physical POS return "
            "to verify eligible return quantities and loyalty point reversal."
        ),
        "required_data_domains": ["product_variants", "inventory", "prices"],
        "target_invariants": [
            "INV_RETURN_ELIGIBLE_QTY",
            "INV_REFUND_ELIGIBLE_AMOUNT",
            "INV_LOYALTY_REVERSAL_CONSISTENT",
        ],
        "actor_journeys": [
            {
                "actor_key": "omni_returner_1",
                "persona_category": "cross_channel_shopper",
                "channel_type": "online",
                "steps": [
                    {
                        "step_order": 1,
                        "command": "add_to_cart",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 2},
                    },
                    {
                        "step_order": 2,
                        "command": "checkout",
                        "channel_type": "online",
                        "parameters": {"payment_mode": "simulated"},
                    },
                    {
                        "step_order": 3,
                        "command": "earn_points",
                        "channel_type": "online",
                        "parameters": {"order_ref": "LAST_ORDER"},
                    },
                    {
                        "step_order": 4,
                        "command": "initiate_return",
                        "channel_type": "pos",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 1},
                    },
                    {
                        "step_order": 5,
                        "command": "reverse_points",
                        "channel_type": "pos",
                        "parameters": {"order_ref": "LAST_ORDER"},
                    },
                ],
            }
        ],
        "limits": {
            "max_actors": 2,
            "max_total_steps": 12,
            "max_duration_seconds": 60,
            "concurrent_execution": False,
        },
        "expected_outcome": (
            "Cross-channel return reverses loyalty points proportionally to refunded amount."
        ),
    },
    "coupon_reuse_limit": {
        "name": "Single-Use Coupon Reuse & Atomicity Test",
        "category": "coupon_reuse_limit",
        "description": (
            "Submits concurrent and sequential redemptions of a single-use coupon code to verify "
            "atomic usage tracking and validity enforcement."
        ),
        "required_data_domains": ["product_variants", "inventory", "prices", "coupons"],
        "target_invariants": [
            "INV_COUPON_SINGLE_USE_ATOMIC",
            "INV_COUPON_VALIDITY",
            "INV_DISCOUNT_LIMIT",
        ],
        "actor_journeys": [
            {
                "actor_key": "coupon_abuser_a",
                "persona_category": "repeated_coupon_redemption",
                "channel_type": "online",
                "concurrency_group": "coupon_race",
                "steps": [
                    {
                        "step_order": 1,
                        "command": "add_to_cart",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 1},
                    },
                    {
                        "step_order": 2,
                        "command": "apply_coupon",
                        "channel_type": "online",
                        "parameters": {"coupon_code": "ONCE10"},
                    },
                    {
                        "step_order": 3,
                        "command": "checkout",
                        "channel_type": "online",
                        "parameters": {"payment_mode": "simulated"},
                    },
                ],
            },
            {
                "actor_key": "coupon_abuser_b",
                "persona_category": "repeated_coupon_redemption",
                "channel_type": "online",
                "concurrency_group": "coupon_race",
                "steps": [
                    {
                        "step_order": 1,
                        "command": "add_to_cart",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 1},
                    },
                    {
                        "step_order": 2,
                        "command": "apply_coupon",
                        "channel_type": "online",
                        "parameters": {"coupon_code": "ONCE10"},
                    },
                    {
                        "step_order": 3,
                        "command": "checkout",
                        "channel_type": "online",
                        "parameters": {"payment_mode": "simulated"},
                    },
                ],
            },
        ],
        "limits": {
            "max_actors": 4,
            "max_total_steps": 14,
            "max_duration_seconds": 60,
            "concurrent_execution": True,
        },
        "expected_outcome": "Single-use coupon can succeed at most once across concurrent actors.",
    },
    "duplicate_refund": {
        "name": "Duplicate Refund & Idempotency Protection Test",
        "category": "duplicate_refund",
        "description": (
            "Completes an order, initiates a return, and sends duplicate issue_refund commands "
            "with identical and distinct idempotency keys."
        ),
        "required_data_domains": ["product_variants", "inventory", "prices"],
        "target_invariants": ["INV_DUPLICATE_REFUND_IDEMPOTENT", "INV_REFUND_ELIGIBLE_AMOUNT"],
        "actor_journeys": [
            {
                "actor_key": "refund_attacker_1",
                "persona_category": "return_refund_abuse",
                "channel_type": "online",
                "steps": [
                    {
                        "step_order": 1,
                        "command": "add_to_cart",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 1},
                    },
                    {
                        "step_order": 2,
                        "command": "checkout",
                        "channel_type": "online",
                        "parameters": {"payment_mode": "simulated"},
                    },
                    {
                        "step_order": 3,
                        "command": "initiate_return",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 1},
                    },
                    {
                        "step_order": 4,
                        "command": "issue_refund",
                        "channel_type": "online",
                        "idempotency_key": "refund-idem-1",
                        "parameters": {"order_ref": "LAST_ORDER"},
                    },
                    {
                        "step_order": 5,
                        "command": "issue_refund",
                        "channel_type": "online",
                        "idempotency_key": "refund-idem-1",
                        "parameters": {"order_ref": "LAST_ORDER"},
                    },
                ],
            }
        ],
        "limits": {
            "max_actors": 2,
            "max_total_steps": 12,
            "max_duration_seconds": 60,
            "concurrent_execution": False,
        },
        "expected_outcome": (
            "Duplicate refund does not create a second payout or exceed eligible order amount."
        ),
    },
    "loyalty_inconsistency": {
        "name": "Loyalty Earn, Redeem & Return Consistency Test",
        "category": "loyalty_inconsistency",
        "description": (
            "Tests loyalty point earning, partial point redemption on checkout, and point "
            "reversal consistency upon full return."
        ),
        "required_data_domains": ["product_variants", "inventory", "prices"],
        "target_invariants": ["INV_LOYALTY_REVERSAL_CONSISTENT", "INV_PRICE_FLOOR"],
        "actor_journeys": [
            {
                "actor_key": "loyalty_tester_1",
                "persona_category": "loyalty_exploitation",
                "channel_type": "online",
                "steps": [
                    {
                        "step_order": 1,
                        "command": "add_to_cart",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 1},
                    },
                    {
                        "step_order": 2,
                        "command": "redeem_points",
                        "channel_type": "online",
                        "parameters": {"points": 100},
                    },
                    {
                        "step_order": 3,
                        "command": "checkout",
                        "channel_type": "online",
                        "parameters": {"payment_mode": "simulated"},
                    },
                    {
                        "step_order": 4,
                        "command": "initiate_return",
                        "channel_type": "online",
                        "parameters": {"sku": "SKU-DEMO-1", "quantity": 1},
                    },
                    {
                        "step_order": 5,
                        "command": "reverse_points",
                        "channel_type": "online",
                        "parameters": {"order_ref": "LAST_ORDER"},
                    },
                ],
            }
        ],
        "limits": {
            "max_actors": 2,
            "max_total_steps": 12,
            "max_duration_seconds": 60,
            "concurrent_execution": False,
        },
        "expected_outcome": (
            "Loyalty ledger balances remain consistent with policy after return."
        ),
    },
}


class DeterministicScenarioProvider(AIProvider):
    """Generates seeded, reproducible scenario JSON from curated templates."""

    def __init__(self, categories: list[ScenarioCategory], count: int, seed: int) -> None:
        self._categories = categories
        self._count = count
        self._seed = seed

    @property
    def provider_name(self) -> str:
        return "deterministic_fixture"

    @property
    def model_name(self) -> str:
        return "scenario-fixture-v1"

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 2000,
    ) -> AIProviderResponse:
        del system_prompt, user_prompt, max_tokens
        rng = random.Random(self._seed)  # noqa: S311
        scenarios: list[dict[str, Any]] = []

        for idx in range(self._count):
            cat = self._categories[idx % len(self._categories)]
            base = json.loads(json.dumps(CURATED_SCENARIO_TEMPLATES[cat]))
            suffix = rng.randint(100, 999)
            base["name"] = f"{base['name']} #{idx + 1}-{suffix}"
            scenarios.append(base)

        return AIProviderResponse(
            raw_text=json.dumps({"scenarios": scenarios}),
            provider=self.provider_name,
            model_name=self.model_name,
            usage={"seed": self._seed, "count": len(scenarios)},
        )
