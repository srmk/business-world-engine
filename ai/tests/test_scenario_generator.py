"""Unit tests for Phase 6 Scenario Generator, Pydantic schemas, and 6-gate validator."""

import copy
import json
from typing import get_args

import pytest

from ai.providers.base import AIProvider, AIProviderResponse
from ai.providers.deterministic_scenarios import (
    CURATED_SCENARIO_TEMPLATES,
    DeterministicScenarioProvider,
)
from ai.scenario_generator.generator import ScenarioGenerationError, ScenarioGenerator
from ai.scenario_generator.validator import validate_scenario_pipeline
from ai.schemas.scenario import ScenarioCategory, ScenarioPayload


class StubRawScenarioProvider(AIProvider):
    """Stub AI provider returning arbitrary raw JSON text for schema validation tests."""

    def __init__(self, raw_text: str) -> None:
        self._raw_text = raw_text

    @property
    def provider_name(self) -> str:
        return "stub_ai"

    @property
    def model_name(self) -> str:
        return "stub-model"

    def generate_structured(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2000
    ) -> AIProviderResponse:
        del system_prompt, user_prompt, max_tokens
        return AIProviderResponse(
            raw_text=self._raw_text,
            provider=self.provider_name,
            model_name=self.model_name,
        )


def test_curated_templates_cover_all_seven_categories_and_pass_validation() -> None:
    categories = set(get_args(ScenarioCategory))
    assert set(CURATED_SCENARIO_TEMPLATES.keys()) == categories
    assert len(categories) == 7

    for cat in categories:
        parsed, report = validate_scenario_pipeline(CURATED_SCENARIO_TEMPLATES[cat])
        assert parsed is not None
        assert report.passed is True
        assert len(report.gates) == 6
        assert all(g.passed for g in report.gates)


def test_deterministic_scenario_generator_reproducibility() -> None:
    categories: list[ScenarioCategory] = list(get_args(ScenarioCategory))
    gen1 = ScenarioGenerator(DeterministicScenarioProvider(categories, count=7, seed=123))
    gen2 = ScenarioGenerator(DeterministicScenarioProvider(categories, count=7, seed=123))

    bundle1 = gen1.generate(categories=categories, count=7, retailer_context="Acme", seed=123)
    bundle2 = gen2.generate(categories=categories, count=7, retailer_context="Acme", seed=123)

    assert len(bundle1.scenarios) == 7
    assert [s.model_dump() for s in bundle1.scenarios] == [
        s.model_dump() for s in bundle2.scenarios
    ]
    assert {s.category for s in bundle1.scenarios} == set(categories)


def test_rejects_prohibited_commands_urls_code_and_production_writes() -> None:
    base = copy.deepcopy(CURATED_SCENARIO_TEMPLATES["promotion_discount_stacking"])

    # 1. Disallowed command
    bad_cmd = copy.deepcopy(base)
    bad_cmd["actor_journeys"][0]["steps"][0]["command"] = "execute_sql"
    parsed, report = validate_scenario_pipeline(bad_cmd)
    assert parsed is None
    assert report.passed is False
    assert report.gates[0].gate == "schema_validation"
    assert report.gates[0].passed is False

    # 2. Production write / URL / script injection in parameters or text
    bad_url = copy.deepcopy(base)
    bad_url["expected_outcome"] = "Send production_write to https://prod.retailer.example/api"
    parsed_url, report_url = validate_scenario_pipeline(bad_url)
    assert parsed_url is None
    assert report_url.passed is False

    bad_code = copy.deepcopy(base)
    bad_code["actor_journeys"][0]["steps"][0]["parameters"] = {
        "payload": "<script>eval(1)</script>"
    }
    parsed_code, report_code = validate_scenario_pipeline(bad_code)
    assert parsed_code is None
    assert report_code.passed is False


def test_malformed_ai_json_raises_generation_error() -> None:
    provider = StubRawScenarioProvider("not-valid-json")
    gen = ScenarioGenerator(provider)
    with pytest.raises(ScenarioGenerationError):
        gen.generate(categories=["duplicate_refund"], count=1, seed=42)

    bad_schema_json = json.dumps({"scenarios": [{"name": "incomplete"}]})
    gen2 = ScenarioGenerator(StubRawScenarioProvider(bad_schema_json))
    with pytest.raises(ScenarioGenerationError):
        gen2.generate(categories=["duplicate_refund"], count=1, seed=42)


def test_batch_size_bounds_enforced() -> None:
    gen = ScenarioGenerator(DeterministicScenarioProvider(["duplicate_refund"], count=1, seed=1))
    with pytest.raises(ValueError):
        gen.generate(categories=["duplicate_refund"], count=0, seed=1)
    with pytest.raises(ValueError):
        gen.generate(categories=["duplicate_refund"], count=8, seed=1)


def test_six_gate_validator_rejects_policy_limits_missing_data_and_missing_invariants() -> None:
    # Gate 2: Draft business configuration rejected
    loyalty_tpl = copy.deepcopy(CURATED_SCENARIO_TEMPLATES["loyalty_inconsistency"])
    _, draft_report = validate_scenario_pipeline(
        loyalty_tpl,
        config_version_id="cfg-v1",
        config_status="draft",
        config_policy={"loyalty_rules": {"loyalty_enabled": True}},
    )
    assert draft_report.passed is False
    gate_map = {g.gate: g for g in draft_report.gates}
    assert gate_map["business_policy_validation"].passed is False

    # Gate 2: Loyalty commands rejected when loyalty_enabled=False
    _, disabled_loyalty_report = validate_scenario_pipeline(
        loyalty_tpl,
        config_version_id="cfg-v1",
        config_status="published",
        config_policy={"loyalty_rules": {"loyalty_enabled": False}},
    )
    assert disabled_loyalty_report.passed is False
    assert {g.gate: g for g in disabled_loyalty_report.gates}[
        "business_policy_validation"
    ].passed is False

    # Gate 4: Resource limit violation (max_actors < actual actors)
    race_tpl = copy.deepcopy(CURATED_SCENARIO_TEMPLATES["concurrent_inventory_race"])
    race_tpl["limits"]["max_actors"] = 1
    parsed_race = ScenarioPayload.model_validate(race_tpl)
    _, limit_report = validate_scenario_pipeline(parsed_race)
    assert limit_report.passed is False
    assert {g.gate: g for g in limit_report.gates}["resource_limit_validation"].passed is False

    # Gate 5: Missing canonical data domain in snapshot
    coupon_tpl = copy.deepcopy(CURATED_SCENARIO_TEMPLATES["coupon_reuse_limit"])
    _, missing_data_report = validate_scenario_pipeline(
        coupon_tpl,
        snapshot_id="snap-1",
        snapshot_domain_counts={"product_variants": 3, "inventory": 3, "prices": 3},
        require_snapshot_data=True,
    )
    assert missing_data_report.passed is False
    assert {g.gate: g for g in missing_data_report.gates}[
        "required_data_validation"
    ].passed is False

    # Gate 6: Target invariants omit recommended invariants for category
    bad_inv_tpl = copy.deepcopy(CURATED_SCENARIO_TEMPLATES["duplicate_refund"])
    bad_inv_tpl["target_invariants"] = ["INV_STOCK_NON_NEGATIVE"]
    _, inv_report = validate_scenario_pipeline(bad_inv_tpl)
    assert inv_report.passed is False
    assert {g.gate: g for g in inv_report.gates}[
        "invariant_coverage_validation"
    ].passed is False
