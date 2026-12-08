"""Tests for Part A (Campaign Understanding Agent) and Part B (Shopper Persona Generator)."""

import json
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, select

from backend.app.ai.agents.campaign_understanding import (
    CampaignUnderstandingAgent,
    CampaignUnderstandingAgentOutput,
    CampaignUnderstandRequest,
)
from backend.app.ai.agents.persona_generator import (
    GeneratedPersonaCohortOutput,
    ShopperPersonaGeneratorAgent,
)
from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.gemini.telemetry import AIUsageTracker
from backend.app.domains.agents.models import Shopper, ShopperPersona
from backend.app.domains.agents.schemas import ShopperPopulationConfiguration
from backend.app.domains.agents.service import default_population_configuration


class _FixedModelsAPI:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def generate_content(self, **_kwargs: Any) -> Any:
        return SimpleNamespace(
            text=json.dumps(self._payload),
            function_calls=[],
            usage_metadata=SimpleNamespace(
                prompt_token_count=100,
                candidates_token_count=55,
                total_token_count=155,
            ),
        )


def _mock_client(payload: dict[str, Any]) -> GeminiClient:
    sdk = SimpleNamespace(aio=SimpleNamespace(models=_FixedModelsAPI(payload)))
    cfg = GeminiConfig(
        api_key=SecretStr("AIzaSyMockAgentTestKey1234567890"),
        model="gemini-2.5-flash",
        mode="live",
        timeout_seconds=5.0,
        max_output_tokens=2048,
        temperature=0.2,
        max_retries=0,
        retry_backoff_seconds=0.0,
        fallback_on_error=False,
    )
    return GeminiClient(cfg, sdk_client=sdk, usage_tracker=AIUsageTracker())


@pytest.mark.asyncio
async def test_part_a_campaign_understanding_agent_weekend_sale_and_clarification() -> None:
    prompt = (
        "Weekend Sale: 30% off selected jackets with an additional loyalty coupon. "
        "Customers earn loyalty points for eligible purchases."
    )
    mocked_out = {
        "status": "parsed",
        "clarification_required": False,
        "clarification_questions": [],
        "ambiguous_fields": [],
        "parsed_rules": {
            "campaign_name": "Weekend Sale",
            "discount_type": "percentage",
            "discount_percentage": 30,
            "discount_amount": None,
            "eligible_products_categories": ["Jackets"],
            "coupon_stacking_allowed": True,
            "loyalty_eligible": True,
            "purchase_conditions": [
                "Applicable to selected items in Jackets",
                "Customers earn loyalty points for eligible purchases",
            ],
            "refund_conditions": [],
            "campaign_restrictions": [
                "Minimum margin floor unspecified in campaign brief",
            ],
            "currency": "INR",
            "minimum_margin_percent": None,
        },
    }

    # Verify with mocked Gemini response
    live_agent = CampaignUnderstandingAgent(client=_mock_client(mocked_out))
    res = await live_agent.understand(CampaignUnderstandRequest(prompt=prompt))
    assert res.status == "parsed"
    assert res.clarification_required is False
    assert res.parsed_rules is not None
    assert res.parsed_rules.campaign_name == "Weekend Sale"
    assert res.parsed_rules.discount_type == "percentage"
    assert float(res.parsed_rules.discount_percentage or 0) == 30.0
    assert res.parsed_rules.eligible_products_categories == ["Jackets"]
    assert res.parsed_rules.coupon_stacking_allowed is True
    assert res.parsed_rules.loyalty_eligible is True
    assert res.parsed_rules.purchase_conditions
    assert res.parsed_rules.campaign_restrictions
    assert res.structured_config is not None
    assert res.structured_config.allow_loyalty_coupon is True

    # Verify offline deterministic analyzer on ambiguous prompt requests clarification
    ambiguous = await live_agent.understand(
        CampaignUnderstandRequest(prompt="Holiday sale: give a big discount on some items maybe")
    )
    assert ambiguous.status == "needs_clarification"
    assert ambiguous.clarification_required is True
    assert len(ambiguous.clarification_questions) >= 2
    assert ambiguous.parsed_rules is None
    assert ambiguous.structured_config is None


def test_part_a_and_b_strict_pydantic_validation_guards() -> None:
    # Part A must reject parsed without parsed_rules or clarification_required without questions
    with pytest.raises(ValidationError):
        CampaignUnderstandingAgentOutput.model_validate(
            {
                "status": "needs_clarification",
                "clarification_required": True,
                "clarification_questions": [],
            }
        )

    with pytest.raises(ValidationError):
        CampaignUnderstandingAgentOutput.model_validate(
            {
                "status": "parsed",
                "clarification_required": False,
                "parsed_rules": None,
            }
        )


@pytest.mark.asyncio
async def test_part_b_persona_generator_cohort_schema_and_no_scripted_journeys() -> None:
    generator = ShopperPersonaGeneratorAgent()
    cohort, _meta = await generator.generate_cohort()
    assert len(cohort.personas) == 4
    assert len(cohort.shoppers) == 20

    assert {p.name for p in cohort.personas} == {
        "Coupon Stacker",
        "Cross-Channel Returner",
        "Flash Buyer",
        "Normal Shopper",
    }
    for persona in cohort.personas:
        assert persona.persona_id
        assert persona.shopping_goal
        assert persona.behaviour_description
        assert persona.shopping_preferences
        assert persona.preferred_channel in {"ecommerce", "physical_store", "omnichannel"}
        assert persona.decision_characteristics
        assert len(persona.potential_business_risks) >= 1

    # Exactly 5 shoppers per persona and all 20 customer_ids unique
    assert len({s.customer_id for s in cohort.shoppers}) == 20
    assert all(s.shopping_objective and s.profile for s in cohort.shoppers)

    # Reject scripted journeys in persona or shopper payloads
    bad_payload = cohort.model_dump(mode="json")
    bad_payload["shoppers"][0]["profile"]["steps"] = ["GET /products", "POST /orders"]
    with pytest.raises(ValidationError):
        GeneratedPersonaCohortOutput.model_validate(bad_payload)

    # Reject non-20 total shoppers or uneven persona counts
    uneven_payload = cohort.model_dump(mode="json")
    uneven_payload["shoppers"] = uneven_payload["shoppers"][:19]
    with pytest.raises(ValidationError):
        GeneratedPersonaCohortOutput.model_validate(uneven_payload)

    valid_population = default_population_configuration()
    invalid_population = {
        **valid_population.model_dump(),
        "total_shoppers": valid_population.total_shoppers - 1,
    }
    with pytest.raises(ValidationError):
        ShopperPopulationConfiguration.model_validate(invalid_population)


def test_part_a_and_b_endpoints_and_sqlite_persistence(client: TestClient) -> None:
    demo_login = client.post("/api/v1/auth/demo")
    assert demo_login.status_code == 200
    headers = {
        "Authorization": f"Bearer {demo_login.json()['data']['access_token']}",
    }

    # Part A endpoint: review before save + clarification
    understand_res = client.post(
        "/api/campaigns/understand",
        json={
            "prompt": (
                "Weekend Sale: 30% off selected jackets with an additional loyalty coupon. "
                "Customers earn loyalty points for eligible purchases."
            )
        },
        headers=headers,
    )
    assert understand_res.status_code == 200
    u_data = understand_res.json()["data"]
    assert u_data["status"] == "parsed"
    assert u_data["parsed_rules"]["campaign_name"] == "Weekend Sale"
    assert u_data["parsed_rules"]["discount_percentage"] == 30
    assert u_data["parsed_rules"]["eligible_products_categories"] == ["Jackets"]
    assert u_data["parsed_rules"]["coupon_stacking_allowed"] is True
    assert u_data["parsed_rules"]["loyalty_eligible"] is True

    clarify_res = client.post(
        "/api/campaigns/understand",
        json={"prompt": "Run a big promo soon on seasonal items"},
        headers=headers,
    )
    assert clarify_res.status_code == 200
    assert clarify_res.json()["data"]["clarification_required"] is True
    assert clarify_res.json()["data"]["parsed_rules"] is None

    # Part B endpoint: generate & persist 4 personas + 20 shoppers in SQLite
    unauthenticated = client.get("/api/population-configuration")
    assert unauthenticated.status_code == 401

    default_config_res = client.get("/api/population-configuration", headers=headers)
    assert default_config_res.status_code == 200
    assert default_config_res.json()["data"]["total_shoppers"] == 20
    assert default_config_res.json()["data"]["channel_distribution"] == {
        "ecommerce": 10,
        "physical_store": 10,
    }

    foreign_simulation_res = client.post(
        "/api/personas/generate",
        json={"simulation_id": "00000000-0000-0000-0000-000000000001"},
        headers=headers,
    )
    assert foreign_simulation_res.status_code == 404

    gen_res = client.post("/api/personas/generate", json={}, headers=headers)
    assert gen_res.status_code == 201
    gen_data = gen_res.json()["data"]
    assert gen_data["personas_count"] == 4
    assert gen_data["shoppers_count"] == 20

    # Verify idempotent persistence via GET /api/personas & GET /api/shoppers
    gen_res_repeat = client.post("/api/personas/generate", json={}, headers=headers)
    assert gen_res_repeat.status_code == 201

    personas_res = client.get("/api/personas", headers=headers)
    assert personas_res.status_code == 200
    personas = personas_res.json()["data"]
    names = {p["name"] for p in personas}
    assert {
        "Coupon Stacker",
        "Cross-Channel Returner",
        "Flash Buyer",
        "Normal Shopper",
    }.issubset(names)

    shoppers_res = client.get("/api/shoppers", headers=headers)
    assert shoppers_res.status_code == 200
    shoppers = shoppers_res.json()["data"]
    # 3 baseline seeded shoppers + 20 generated shoppers = 23 total distinct handles
    generated = [s for s in shoppers if s["customer_id"].startswith("CUST-")]
    assert len(generated) == 20
    assert len({s["customer_id"] for s in generated}) == 20
    assert all(s["loyalty_points_balance"] > 0 for s in generated)

    configuration = default_config_res.json()["data"]
    configuration["total_shoppers"] = 16
    configuration["personas"] = [
        {
            **persona,
            "shopper_count": 4,
            "enabled": True,
            "shopping_objective": f"Configured objective for {persona['persona_type']}",
        }
        for persona in configuration["personas"]
    ]
    configuration["channel_distribution"] = {"ecommerce": 9, "physical_store": 7}
    configuration["simulation_settings"] = {
        "max_tool_calls_per_shopper": 12,
        "concurrency_level": 3,
        "seed": 2026,
        "reset_sandbox_state": True,
    }
    saved_config_res = client.put(
        "/api/population-configuration",
        json=configuration,
        headers=headers,
    )
    assert saved_config_res.status_code == 200
    assert saved_config_res.json()["data"]["total_shoppers"] == 16

    regenerated_res = client.post("/api/personas/generate", json={}, headers=headers)
    assert regenerated_res.status_code == 201

    updated_shoppers = client.get("/api/shoppers", headers=headers).json()["data"]
    active_generated = [
        shopper
        for shopper in updated_shoppers
        if shopper["customer_id"].startswith("CUST-") and shopper["status"] == "ready"
    ]
    assert len(active_generated) == 16
    assert sum(shopper["preferred_channel"] == "ecommerce" for shopper in active_generated) == 9
    assert (
        sum(shopper["preferred_channel"] == "physical_store" for shopper in active_generated)
        == 7
    )
    assert all(
        "Configured objective" in shopper["shopping_objective"]
        for shopper in active_generated
    )

    simulation_res = client.post("/api/simulations", json={})
    assert simulation_res.status_code == 201
    simulation = simulation_res.json()["data"]
    assert len(simulation["sessions"]) == 16
    assert simulation["concurrency_level"] == 3
    assert simulation["max_tool_calls_per_shopper"] == 12
    assert simulation["seed"] == 2026
    assert simulation["reset_sandbox_state"] is True
    assert sum(
        shopper_session["active_channel"] == "ecommerce"
        for shopper_session in simulation["sessions"]
    ) == 9
    assert sum(
        shopper_session["active_channel"] == "physical_store"
        for shopper_session in simulation["sessions"]
    ) == 7

    invalid_configuration = dict(configuration)
    invalid_configuration["channel_distribution"] = {
        "ecommerce": 10,
        "physical_store": 7,
    }
    assert (
        client.put(
            "/api/population-configuration",
            json=invalid_configuration,
            headers=headers,
        ).status_code
        == 422
    )


@pytest.mark.asyncio
async def test_generated_personas_and_shoppers_persisted_in_sqlite_counts(
    client: TestClient,
) -> None:
    demo_login = client.post("/api/v1/auth/demo")
    headers = {
        "Authorization": f"Bearer {demo_login.json()['data']['access_token']}",
    }
    client.post("/api/personas/generate", json={}, headers=headers)
    app = client.app  # type: ignore[attr-defined]
    db_mgr = app.state.db_manager
    async with db_mgr.session() as session:
        generated_persona_count = await session.scalar(
            select(func.count(ShopperPersona.id)).where(
                ShopperPersona.code.in_(
                    [
                        "PERSONA_COUPON_STACKER",
                        "PERSONA_CROSS_CHANNEL_RETURNER",
                        "PERSONA_FLASH_BUYER",
                        "PERSONA_NORMAL_SHOPPER",
                    ]
                )
            )
        )
        generated_shopper_count = await session.scalar(
            select(func.count(Shopper.id)).where(Shopper.customer_id.like("CUST-%"))
        )
        assert generated_persona_count == 4
        assert generated_shopper_count == 20
