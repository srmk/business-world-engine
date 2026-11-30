"""Deterministic evidence-grounded explanation provider for tests and offline review."""

import json
from typing import Any

from ai.providers.base import AIProvider, AIProviderResponse


class DeterministicRootCauseProvider(AIProvider):
    """Synthesizes structured JSON explanation directly from verified finding evidence."""

    def __init__(
        self,
        *,
        invariant_id: str,
        expected_result: str,
        actual_result: str,
        affected_entities: list[dict[str, Any]],
        evidence_trace_ids: list[str],
    ) -> None:
        self._invariant_id = invariant_id
        self._expected = expected_result
        self._actual = actual_result
        self._entities = affected_entities
        self._trace_ids = evidence_trace_ids

    @property
    def provider_name(self) -> str:
        return "deterministic_fixture"

    @property
    def model_name(self) -> str:
        return "root-cause-fixture-v1"

    def generate_structured(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2000
    ) -> AIProviderResponse:
        del system_prompt, user_prompt, max_tokens
        cited = self._trace_ids[:10]
        entity_count = len(self._entities)
        facts = [
            f"Invariant {self._invariant_id} failed deterministically: {self._actual}",
            f"Expected policy constraint: {self._expected}",
            f"Observed {entity_count} affected entity record(s) across {len(cited)} trace(s).",
        ]
        hypotheses = [
            f"Configured retailer policy or transaction guard for {self._invariant_id} permitted "
            "an edge-case state transition.",
            "Human review should verify whether channel overrides or concurrency settings "
            "relaxed the safeguard.",
        ]
        remediation = [
            f"Review and tighten policy rules covering {self._invariant_id} in a draft "
            "Business Configuration version.",
            "Run a targeted finding retest against an updated published configuration version.",
        ]
        payload = {
            "summary": (
                f"Deterministic audit confirmed {self._invariant_id} violation affecting "
                f"{entity_count} entity record(s); likely caused by permissive policy or lock gaps."
            ),
            "confirmed_facts": facts,
            "hypotheses": hypotheses,
            "cited_trace_ids": cited,
            "remediation_options": remediation,
        }
        return AIProviderResponse(
            raw_text=json.dumps(payload),
            provider=self.provider_name,
            model_name=self.model_name,
        )
