"""Persona generator enforcing batch limits, strict schemas, and AI safety boundaries."""

import json
import re
from dataclasses import dataclass

from pydantic import ValidationError

from ai.prompts.persona_prompts import PERSONA_PROMPT_VERSION, build_persona_prompts
from ai.providers.base import AIProvider, AIProviderError
from ai.schemas.persona import PersonaBatchOutput, PersonaCategory, PersonaPayload

MAX_PERSONAS_PER_BATCH = 10
JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class PersonaGenerationError(RuntimeError):
    """Raised when AI output fails JSON parsing, schema validation, or safety rules."""


@dataclass(frozen=True)
class GeneratedPersonaBundle:
    """Validated persona batch with full reproducibility provenance."""

    personas: list[PersonaPayload]
    provider: str
    model_name: str
    prompt_version: str
    generation_seed: int | None


class PersonaGenerator:
    """Generates and strictly validates virtual shopper behavioral profiles."""

    def __init__(self, provider: AIProvider) -> None:
        self.provider = provider

    def generate(
        self,
        categories: list[PersonaCategory],
        count: int,
        retailer_context: str = "",
        seed: int | None = None,
    ) -> GeneratedPersonaBundle:
        if not categories:
            raise ValueError("At least one persona category must be selected.")
        if count < 1 or count > MAX_PERSONAS_PER_BATCH:
            raise ValueError(
                f"Persona generation count must be between 1 and {MAX_PERSONAS_PER_BATCH}."
            )

        system_prompt, user_prompt = build_persona_prompts(
            categories=categories,
            count=count,
            retailer_context=retailer_context,
        )

        try:
            response = self.provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                max_tokens=2500,
            )
        except AIProviderError:
            raise

        cleaned_text = JSON_FENCE_RE.sub("", response.raw_text.strip()).strip()
        try:
            raw_json = json.loads(cleaned_text)
        except json.JSONDecodeError as exc:
            raise PersonaGenerationError(
                f"AI provider returned invalid JSON: {exc.msg}"
            ) from exc

        try:
            validated = PersonaBatchOutput.model_validate(raw_json)
        except ValidationError as exc:
            first_msg = exc.errors()[0]["msg"]
            raise PersonaGenerationError(
                f"AI output rejected by strict persona schema/policy validator: {first_msg}"
            ) from exc

        if len(validated.personas) > MAX_PERSONAS_PER_BATCH:
            raise PersonaGenerationError("AI output exceeded maximum batch limit.")

        return GeneratedPersonaBundle(
            personas=validated.personas,
            provider=response.provider,
            model_name=response.model_name,
            prompt_version=PERSONA_PROMPT_VERSION,
            generation_seed=seed,
        )
