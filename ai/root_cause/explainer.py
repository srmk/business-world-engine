"""Generates and validates evidence-grounded AI root-cause explanations."""

import json
from typing import Any

from pydantic import ValidationError

from ai.prompts.root_cause_prompts import (
    ROOT_CAUSE_PROMPT_VERSION,
    build_root_cause_prompts,
)
from ai.providers.base import AIProvider
from ai.schemas.root_cause import RootCauseExplanationPayload, RootCauseExplanationRecord


class RootCauseExplanationError(RuntimeError):
    """Raised when AI explanation JSON is malformed, unsafe, or invents trace IDs."""


class RootCauseExplainer:
    """Validates AI root-cause summaries strictly against verified trace evidence."""

    def __init__(self, provider: AIProvider) -> None:
        self._provider = provider

    def explain(
        self,
        *,
        invariant_id: str,
        title: str,
        expected_result: str,
        actual_result: str,
        affected_entities: list[dict[str, Any]],
        evidence_trace_ids: list[str],
        trace_summaries: list[dict[str, Any]],
    ) -> RootCauseExplanationRecord:
        system_prompt, user_prompt = build_root_cause_prompts(
            invariant_id=invariant_id,
            title=title,
            expected_result=expected_result,
            actual_result=actual_result,
            affected_entities=affected_entities,
            evidence_trace_ids=evidence_trace_ids,
            trace_summaries=trace_summaries,
        )
        response = self._provider.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=1600,
        )
        raw_text = response.raw_text.strip()
        if raw_text.startswith("```"):
            lines = [ln for ln in raw_text.splitlines() if not ln.strip().startswith("```")]
            raw_text = "\n".join(lines).strip()

        try:
            raw_obj = json.loads(raw_text)
            parsed = RootCauseExplanationPayload.model_validate(raw_obj)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise RootCauseExplanationError(
                f"AI root-cause output failed schema validation: {exc}"
            ) from exc

        verified_set = set(evidence_trace_ids)
        invented = [tid for tid in parsed.cited_trace_ids if tid not in verified_set]
        if invented:
            raise RootCauseExplanationError(
                f"AI explanation cited unverified or invented trace ID(s): {', '.join(invented)}."
            )

        return RootCauseExplanationRecord(
            provider=response.provider,
            model_name=response.model_name,
            prompt_version=ROOT_CAUSE_PROMPT_VERSION,
            summary=parsed.summary,
            confirmed_facts=parsed.confirmed_facts,
            hypotheses=parsed.hypotheses,
            cited_trace_ids=parsed.cited_trace_ids,
            remediation_options=parsed.remediation_options,
        )
