"""Prompt builder for evidence-grounded root-cause explanation."""

import json
from typing import Any

from ai.prompts.persona_prompts import sanitize_prompt_context

ROOT_CAUSE_PROMPT_VERSION = "1.0.0"


def build_root_cause_prompts(
    *,
    invariant_id: str,
    title: str,
    expected_result: str,
    actual_result: str,
    affected_entities: list[dict[str, Any]],
    evidence_trace_ids: list[str],
    trace_summaries: list[dict[str, Any]],
) -> tuple[str, str]:
    """Construct strict evidence-grounded prompt for root-cause summarization."""
    system_prompt = (
        "You are an omnichannel retail verification analyst explaining an already verified "
        "deterministic invariant violation.\n"
        "Strict rules:\n"
        "1. Output ONLY valid JSON matching "
        '{"summary":..., "confirmed_facts":[...], "hypotheses":[...], '
        '"cited_trace_ids":[...], "remediation_options":[...]}.\n'
        "2. Distinguish confirmed facts directly observed in the evidence from hypotheses.\n"
        "3. Cite ONLY trace IDs present in evidence_trace_ids. Never invent missing events.\n"
        "4. Never claim the invariant passed or automatically apply policy changes.\n"
        "5. Never include URLs, code, or shell commands.\n"
    )
    user_payload = {
        "invariant_id": invariant_id,
        "title": sanitize_prompt_context(title, 200),
        "expected_result": sanitize_prompt_context(expected_result, 300),
        "actual_result": sanitize_prompt_context(actual_result, 300),
        "affected_entities": affected_entities[:10],
        "evidence_trace_ids": evidence_trace_ids[:20],
        "trace_summaries": trace_summaries[:10],
    }
    user_prompt = (
        "Summarize the root cause and propose human-reviewable remediation options for this "
        f"verified finding:\n{json.dumps(user_payload, sort_keys=True)}"
    )
    return system_prompt, user_prompt
