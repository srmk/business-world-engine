"""Scenario generator enforcing batch limits and strict schema validation."""

import json
import re
from dataclasses import dataclass

from pydantic import ValidationError

from ai.prompts.scenario_prompts import SCENARIO_PROMPT_VERSION, build_scenario_prompts
from ai.providers.base import AIProvider, AIProviderError
from ai.schemas.scenario import ScenarioBatchOutput, ScenarioCategory, ScenarioPayload

MAX_SCENARIOS_PER_BATCH = 7
JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class ScenarioGenerationError(RuntimeError):
    """Raised when AI scenario output fails JSON parsing or strict schema validation."""


@dataclass(frozen=True)
class GeneratedScenarioBundle:
    """Validated batch of proposed scenarios with reproducibility metadata."""

    scenarios: list[ScenarioPayload]
    provider: str
    model_name: str
    prompt_version: str
    generation_seed: int | None


class ScenarioGenerator:
    """Proposes structured scenarios via AIProvider and rejects malformed outputs."""

    def __init__(self, provider: AIProvider) -> None:
        self.provider = provider

    def generate(
        self,
        categories: list[ScenarioCategory],
        count: int,
        retailer_context: str = "",
        seed: int | None = None,
    ) -> GeneratedScenarioBundle:
        if not categories:
            raise ValueError("At least one scenario category is required.")
        if count < 1 or count > MAX_SCENARIOS_PER_BATCH:
            raise ValueError(
                f"Scenario generation count must be between 1 and {MAX_SCENARIOS_PER_BATCH}."
            )

        system_prompt, user_prompt = build_scenario_prompts(
            categories=categories,
            count=count,
            retailer_context=retailer_context,
        )

        try:
            response = self.provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                max_tokens=3000,
            )
        except AIProviderError:
            raise

        cleaned = JSON_FENCE_RE.sub("", response.raw_text.strip()).strip()
        try:
            raw_json = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ScenarioGenerationError(
                f"AI provider returned invalid scenario JSON: {exc.msg}"
            ) from exc

        try:
            validated = ScenarioBatchOutput.model_validate(raw_json)
        except ValidationError as exc:
            first_msg = exc.errors()[0]["msg"]
            raise ScenarioGenerationError(
                f"AI scenario rejected by strict schema validator: {first_msg}"
            ) from exc

        return GeneratedScenarioBundle(
            scenarios=validated.scenarios,
            provider=response.provider,
            model_name=response.model_name,
            prompt_version=SCENARIO_PROMPT_VERSION,
            generation_seed=seed,
        )
