"""Strict Pydantic contracts for Gemini Intelligence Layer inputs and structured outputs."""

import re
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_DISALLOWED_SQL_OR_CODE_RE = re.compile(
    r"(?:;\s*(?:drop|delete|insert|update|alter)\s+|__import__|eval\s*\(|exec\s*\(|<\s*script)",
    re.IGNORECASE,
)


def _assert_safe_text(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if _DISALLOWED_SQL_OR_CODE_RE.search(cleaned):
        raise ValueError(f"{field_name} contains disallowed executable or SQL instructions.")
    return cleaned


class GeminiGenerationResult(BaseModel):
    """Structured metadata, token accounting, and parsed payload returned by GeminiClient."""

    model_config = ConfigDict(extra="forbid")

    request_id: str = ""
    task_type: str = "structured_generation"
    provider: Literal["google_gemini", "deterministic_fallback"]
    model: str
    raw_text: str
    parsed_json: dict[str, Any]
    usage: dict[str, Any] = Field(default_factory=dict)
    attempts: int = 1
    latency_ms: float = 0.0
    fallback_reason: str | None = None


class GeneratedShopperPersona(BaseModel):
    """Structured synthetic shopper persona blueprint (strictly behavioral, non-sensitive)."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=255)
    persona_type: Literal[
        "normal",
        "coupon_stacker",
        "flash_buyer",
        "return_abuser",
        "bargain_hunter",
        "omnichannel_switcher",
    ]
    description: str = Field(..., min_length=5, max_length=1000)
    behavioral_traits: dict[str, Any] = Field(default_factory=dict)
    preferred_channel: Literal["ecommerce", "physical_store", "omnichannel"] = "omnichannel"
    adversarial: bool = False
    target_skus: list[str] = Field(default_factory=list)
    max_budget_inr: Decimal = Field(default=Decimal("10000.00"), ge=Decimal("0.00"))

    @field_validator("code", "name", "description")
    @classmethod
    def check_safe(cls, v: str) -> str:
        return _assert_safe_text(v, "persona field")


class GeneratedPersonaSet(BaseModel):
    """Batch of behavioral shopper personas generated for a retail campaign."""

    model_config = ConfigDict(extra="forbid")

    campaign_name: str
    personas: list[GeneratedShopperPersona] = Field(..., min_length=1, max_length=10)


class ShopperToolCallPlan(BaseModel):
    """Validated next allowlisted retail action chosen by autonomous shopper reasoning."""

    model_config = ConfigDict(extra="forbid")

    tool_name: Literal[
        "browse_product",
        "check_inventory",
        "check_pricing",
        "add_to_cart",
        "apply_promotions",
        "place_order",
        "request_return",
        "request_refund",
    ]
    arguments: dict[str, Any] = Field(default_factory=dict)
    rationale: str = Field(..., min_length=3, max_length=1000)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)

    @field_validator("rationale")
    @classmethod
    def sanitize_rationale(cls, v: str) -> str:
        return _assert_safe_text(v, "rationale")


class RootCauseExplanation(BaseModel):
    """Structured explanation of a verified deterministic business safety failure."""

    model_config = ConfigDict(extra="forbid")

    finding_code: str = Field(..., min_length=2, max_length=120)
    summary: str = Field(..., min_length=5, max_length=1000)
    mechanism: str = Field(..., min_length=5, max_length=2000)
    affected_flow: str = Field(..., min_length=2, max_length=255)
    evidence_references: list[str] = Field(default_factory=list)
    severity_assessment: Literal["critical", "high", "medium", "low"]


class CorrectiveRecommendation(BaseModel):
    """Structured remediation guidance using declarative config patches (never executable code)."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=255)
    target_module: str = Field(..., min_length=2, max_length=120)
    recommended_actions: list[str] = Field(..., min_length=1, max_length=10)
    config_patch: dict[str, Any] = Field(default_factory=dict)
    expected_effect: str = Field(..., min_length=5, max_length=1000)
    requires_retest: bool = True


class ExecutiveSummaryOutput(BaseModel):
    """Executive readiness narrative framing the deterministic verdict and estimated exposure."""

    model_config = ConfigDict(extra="forbid")

    headline: str = Field(..., min_length=5, max_length=255)
    verdict_context: str = Field(..., min_length=5, max_length=2000)
    key_risks: list[str] = Field(default_factory=list)
    estimated_exposure_note: str = Field(..., min_length=5, max_length=1000)
    recommended_next_steps: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
