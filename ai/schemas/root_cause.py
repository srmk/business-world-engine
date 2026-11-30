"""Strict Pydantic schemas for AI-assisted root-cause explanations."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

UNSAFE_EXPLANATION_RE = re.compile(
    r"(?i)(https?://|<script|eval\s*\(|exec\s*\(|__import__|subprocess\.|os\.system|"
    r"production_write|auto_apply_policy)"
)


def _assert_safe_text(val: str, label: str) -> str:
    cleaned = val.strip()
    if UNSAFE_EXPLANATION_RE.search(cleaned):
        raise ValueError(f"{label} contains prohibited URL, executable code, or unsafe action.")
    return cleaned


class RootCauseExplanationPayload(BaseModel):
    """Structured AI explanation strictly separating confirmed facts from hypotheses."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=10, max_length=600)
    confirmed_facts: list[str] = Field(min_length=1, max_length=8)
    hypotheses: list[str] = Field(min_length=1, max_length=6)
    cited_trace_ids: list[str] = Field(default_factory=list, max_length=25)
    remediation_options: list[str] = Field(min_length=1, max_length=6)

    @field_validator("summary")
    @classmethod
    def check_summary(cls, v: str) -> str:
        return _assert_safe_text(v, "summary")

    @field_validator("confirmed_facts", "hypotheses", "remediation_options")
    @classmethod
    def check_lists(cls, items: list[str]) -> list[str]:
        return [_assert_safe_text(item, "explanation item") for item in items if item.strip()]


class RootCauseExplanationRecord(BaseModel):
    """Persisted AI-assisted explanation tagged with provenance metadata."""

    ai_assisted: Literal[True] = True
    invariant_status_immutable: Literal[True] = True
    provider: str
    model_name: str
    prompt_version: str
    summary: str
    confirmed_facts: list[str]
    hypotheses: list[str]
    cited_trace_ids: list[str]
    remediation_options: list[str]
