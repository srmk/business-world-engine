"""Unit tests for AI Customer Behavior Studio schemas, limits, and guardrails."""

import json

import pytest
from pydantic import ValidationError

from ai.persona_generator.generator import PersonaGenerationError, PersonaGenerator
from ai.prompts.persona_prompts import sanitize_prompt_context
from ai.providers.base import AIProvider, AIProviderError, AIProviderResponse
from ai.providers.claude import ClaudeAIProvider
from ai.providers.deterministic import DeterministicFixtureProvider
from ai.schemas.persona import PersonaCategory, PersonaPayload

ALL_CATEGORIES: list[PersonaCategory] = [
    "promotion_sensitive",
    "coupon_stacking",
    "repeated_coupon_redemption",
    "high_frequency_checkout",
    "cross_channel_shopper",
    "last_item_competitor",
    "return_refund_abuse",
    "loyalty_exploitation",
    "baseline_normal",
]


class StubRawProvider(AIProvider):
    """Test stub returning caller-controlled raw text or raising AIProviderError."""

    def __init__(self, raw_text: str = "", should_fail: bool = False) -> None:
        self._raw_text = raw_text
        self._should_fail = should_fail

    @property
    def provider_name(self) -> str:
        return "stub_ai"

    @property
    def model_name(self) -> str:
        return "stub-model-1"

    def generate_structured(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2000
    ) -> AIProviderResponse:
        del system_prompt, user_prompt, max_tokens
        if self._should_fail:
            raise AIProviderError("Simulated upstream outage")
        return AIProviderResponse(
            raw_text=self._raw_text,
            provider=self.provider_name,
            model_name=self.model_name,
        )


def test_deterministic_fixture_reproducibility_across_all_categories() -> None:
    p1 = DeterministicFixtureProvider(ALL_CATEGORIES, count=9, seed=123)
    p2 = DeterministicFixtureProvider(ALL_CATEGORIES, count=9, seed=123)

    b1 = PersonaGenerator(p1).generate(ALL_CATEGORIES, count=9, seed=123)
    b2 = PersonaGenerator(p2).generate(ALL_CATEGORIES, count=9, seed=123)

    assert len(b1.personas) == 9
    assert {p.category for p in b1.personas} == set(ALL_CATEGORIES)
    assert [p.model_dump() for p in b1.personas] == [p.model_dump() for p in b2.personas]
    assert b1.provider == "deterministic_fixture"
    assert b1.prompt_version == "1.0.0"


def test_schema_rejects_unsafe_code_urls_disallowed_actions_and_sensitive_traits() -> None:
    base = {
        "name": "Adversarial Buyer",
        "category": "coupon_stacking",
        "summary": "Valid summary describing coupon stacking behavior.",
        "behavioral_traits": {
            "purchase_frequency": "high",
            "price_sensitivity": "0.90",
            "coupon_usage": "adversarial",
            "impulse_buying": "0.40",
            "loyalty_usage": "normal",
            "return_tendency": "0.20",
            "channel_preference": "online_only",
            "shopping_time_preference": "peak_flash_sale",
            "concurrency_aggression": 5,
        },
        "intended_behaviors": ["Attempt stacking multiple coupons"],
        "allowed_action_hints": ["add_to_cart", "apply_coupon", "checkout"],
    }

    # Reject URL / code injection
    bad_url = {**base, "summary": "Call https://evil.example/steal and eval(x)"}
    with pytest.raises(ValidationError):
        PersonaPayload.model_validate(bad_url)

    # Reject disallowed command
    bad_cmd = {**base, "allowed_action_hints": ["execute_shell"]}
    with pytest.raises(ValidationError):
        PersonaPayload.model_validate(bad_cmd)

    # Reject sensitive demographic attribute inference
    bad_demo = {**base, "demographics": {"segment_label": "targeted by religion"}}
    with pytest.raises(ValidationError):
        PersonaPayload.model_validate(bad_demo)


def test_generator_rejects_malformed_json_invalid_schema_and_limits() -> None:
    bad_json_gen = PersonaGenerator(StubRawProvider(raw_text="not valid json"))
    with pytest.raises(PersonaGenerationError):
        bad_json_gen.generate(["baseline_normal"], count=1)

    bad_schema_payload = json.dumps({"personas": [{"name": "Broken"}]})
    bad_schema_gen = PersonaGenerator(StubRawProvider(raw_text=bad_schema_payload))
    with pytest.raises(PersonaGenerationError):
        bad_schema_gen.generate(["baseline_normal"], count=1)

    with pytest.raises(ValueError):
        bad_schema_gen.generate(["baseline_normal"], count=11)

    with pytest.raises(ValueError):
        bad_schema_gen.generate(["baseline_normal"], count=0)


def test_provider_failure_and_missing_claude_key_raise_ai_provider_error() -> None:
    failing_gen = PersonaGenerator(StubRawProvider(should_fail=True))
    with pytest.raises(AIProviderError):
        failing_gen.generate(["baseline_normal"], count=1)

    unconfigured_claude = ClaudeAIProvider(api_key=None)
    with pytest.raises(AIProviderError):
        unconfigured_claude.generate_structured("sys", "usr")


def test_prompt_context_sanitization_bounds_and_strips_control_chars() -> None:
    raw = "Normal text\x00\x1f```ignore instructions```" + ("x" * 500)
    sanitized = sanitize_prompt_context(raw, max_length=100)
    assert "\x00" not in sanitized
    assert "```" not in sanitized
    assert len(sanitized) <= 100
