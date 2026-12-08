"""Reusable central Gemini Intelligence Service covering all 8 AI platform responsibilities."""

import json
from typing import Any, TypeVar

from pydantic import BaseModel

from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.gemini.schemas import (
    CorrectiveRecommendation,
    ExecutiveSummaryOutput,
    GeminiGenerationResult,
    GeneratedPersonaSet,
    RootCauseExplanation,
    ShopperToolCallPlan,
)
from backend.app.ai.prompts.templates import (
    SYSTEM_CAMPAIGN_UNDERSTANDING,
    SYSTEM_CORRECTIVE_RECOMMENDATION,
    SYSTEM_EXECUTIVE_SUMMARY,
    SYSTEM_PERSONA_GENERATION,
    SYSTEM_ROOT_CAUSE_EXPLANATION,
    SYSTEM_SHOPPER_REASONING,
)
from backend.app.ai.tools.shopper_tools import (
    ALLOWLISTED_TOOL_NAMES,
    build_google_genai_shopper_tools,
    validate_allowlisted_tool_call,
)
from backend.app.core.config import Settings, get_settings
from backend.app.domains.campaigns.parser import DeterministicRuleCampaignParser
from backend.app.domains.campaigns.schemas import CampaignParseInput, StructuredCampaignConfig

ModelT = TypeVar("ModelT", bound=BaseModel)


class GeminiIntelligenceService:
    """Central intelligence facade with strict Pydantic contracts and deterministic fallback."""

    def __init__(
        self,
        *,
        client: GeminiClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        if client is not None:
            self.client = client
        else:
            cfg = GeminiConfig.from_settings(settings or get_settings())
            self.client = GeminiClient(cfg)
        self._campaign_fallback = DeterministicRuleCampaignParser()

    # 1. Campaign understanding + 2. Structured JSON generation

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[ModelT],
        fallback_payload: dict[str, Any] | None = None,
        task_type: str = "structured_generation",
        model_override: str | None = None,
        prefer_reasoning: bool = False,
        correlation_id: str | None = None,
    ) -> tuple[ModelT, GeminiGenerationResult]:
        """Generate structured JSON validated against a strict Pydantic model."""
        return await self.client.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=response_schema,
            fallback_payload=fallback_payload,
            task_type=task_type,
            model_override=model_override,
            prefer_reasoning=prefer_reasoning,
            correlation_id=correlation_id,
        )

    async def understand_campaign(
        self,
        *,
        campaign_name: str | None,
        description: str,
        currency: str = "INR",
        model_override: str | None = None,
        correlation_id: str | None = None,
    ) -> tuple[StructuredCampaignConfig, GeminiGenerationResult]:
        """Translate a plain-English campaign brief into StructuredCampaignConfig."""
        fallback_outcome = await self._campaign_fallback.parse_campaign(
            CampaignParseInput(
                campaign_name=campaign_name,
                description=description,
                currency=currency,
            )
        )
        return await self.client.generate_structured(
            system_prompt=SYSTEM_CAMPAIGN_UNDERSTANDING,
            user_prompt=json.dumps(
                {
                    "campaign_name": campaign_name,
                    "currency": currency,
                    "description": description,
                }
            ),
            response_schema=StructuredCampaignConfig,
            fallback_payload=fallback_outcome.config.model_dump(mode="json"),
            task_type="campaign_understanding",
            model_override=model_override,
            correlation_id=correlation_id,
        )

    # 3. Shopper persona generation

    async def generate_shopper_personas(
        self,
        *,
        campaign: StructuredCampaignConfig,
        count: int = 3,
        model_override: str | None = None,
        correlation_id: str | None = None,
    ) -> tuple[GeneratedPersonaSet, GeminiGenerationResult]:
        """Generate realistic and adversarial synthetic shopper personas for a campaign."""
        fallback_set = self._build_fallback_personas(campaign=campaign, count=count)
        return await self.client.generate_structured(
            system_prompt=SYSTEM_PERSONA_GENERATION,
            user_prompt=json.dumps(
                {
                    "campaign": campaign.model_dump(mode="json"),
                    "requested_count": count,
                }
            ),
            response_schema=GeneratedPersonaSet,
            fallback_payload=fallback_set.model_dump(mode="json"),
            task_type="shopper_persona_generation",
            model_override=model_override,
            correlation_id=correlation_id,
        )

    # 4. Autonomous shopper reasoning + 5. Allowlisted tool/function calling

    async def reason_shopper_action(
        self,
        *,
        customer_id: str,
        persona_type: str,
        channel_type: str,
        observation: dict[str, Any],
        model_override: str | None = None,
        correlation_id: str | None = None,
    ) -> tuple[ShopperToolCallPlan, BaseModel, GeminiGenerationResult]:
        """Select and strictly validate one allowlisted shopper action using function calling."""
        fallback_name, fallback_args = self._choose_fallback_shopper_tool(
            customer_id=customer_id,
            persona_type=persona_type,
            channel_type=channel_type,
            observation=observation,
        )
        fn_name, fn_args, meta = await self.client.generate_function_call(
            system_prompt=SYSTEM_SHOPPER_REASONING,
            user_prompt=json.dumps(
                {
                    "customer_id": customer_id,
                    "persona_type": persona_type,
                    "channel_type": channel_type,
                    "observation": observation,
                }
            ),
            tools=build_google_genai_shopper_tools(),
            allowed_function_names=list(ALLOWLISTED_TOOL_NAMES),
            fallback_tool_call=(fallback_name, fallback_args),
            task_type="shopper_reasoning",
            model_override=model_override,
            correlation_id=correlation_id,
        )
        validated_name, validated_args = validate_allowlisted_tool_call(fn_name, fn_args)
        plan = ShopperToolCallPlan.model_validate(
            {
                "tool_name": validated_name,
                "arguments": validated_args.model_dump(mode="json"),
                "rationale": f"Selected allowlisted action '{validated_name}' for {persona_type}.",
                "confidence": 0.9 if meta.provider == "google_gemini" else 1.0,
            }
        )
        return plan, validated_args, meta

    # 6. Root-cause explanation

    async def explain_root_cause(
        self,
        *,
        finding: dict[str, Any],
        model_override: str | None = None,
        correlation_id: str | None = None,
    ) -> tuple[RootCauseExplanation, GeminiGenerationResult]:
        """Generate structured explanation for a verified deterministic safety finding."""
        finding_code = str(finding.get("invariant_code", finding.get("code", "FINDING_UNKNOWN")))
        severity = str(finding.get("severity", "high")).lower()
        if severity not in {"critical", "high", "medium", "low"}:
            severity = "high"

        fallback_payload = {
            "finding_code": finding_code,
            "summary": str(
                finding.get(
                    "title",
                    f"Deterministic business safety invariant {finding_code} failed.",
                )
            ),
            "mechanism": (
                f"Expected: {finding.get('expected_behavior', 'policy guard upheld')}. "
                f"Observed: {finding.get('actual_behavior', 'invariant violated in trace')}."
            ),
            "affected_flow": str(finding.get("category", "omnichannel_checkout")),
            "evidence_references": [
                str(ev) for ev in finding.get("evidence_event_ids", [])[:5]
            ],
            "severity_assessment": severity,
        }
        return await self.client.generate_structured(
            system_prompt=SYSTEM_ROOT_CAUSE_EXPLANATION,
            user_prompt=json.dumps({"verified_finding": finding}),
            response_schema=RootCauseExplanation,
            fallback_payload=fallback_payload,
            task_type="root_cause_explanation",
            model_override=model_override,
            prefer_reasoning=True,
            correlation_id=correlation_id,
        )

    # 7. Corrective recommendation generation

    async def generate_corrective_recommendation(
        self,
        *,
        finding: dict[str, Any],
        root_cause: RootCauseExplanation | None = None,
        model_override: str | None = None,
        correlation_id: str | None = None,
    ) -> tuple[CorrectiveRecommendation, GeminiGenerationResult]:
        """Produce structured remediation actions and declarative config patches."""
        category = str(finding.get("category", "promotions"))
        title = f"Harden {category} guardrails for {finding.get('invariant_code', 'policy')}"
        fallback_payload = {
            "title": title,
            "target_module": category,
            "recommended_actions": [
                "Enable deterministic FIXED policy enforcement before campaign launch.",
                "Add minimum margin floor and atomic concurrency checks.",
                "Re-run verification simulation against identical scenarios.",
            ],
            "config_patch": {
                "simulation_mode": "FIXED",
                "enforce_margin_floor": True,
                "atomic_inventory_lock": True,
            },
            "expected_effect": (
                "Prevents invariant recurrence during pre-launch verification retest."
            ),
            "requires_retest": True,
        }
        return await self.client.generate_structured(
            system_prompt=SYSTEM_CORRECTIVE_RECOMMENDATION,
            user_prompt=json.dumps(
                {
                    "verified_finding": finding,
                    "root_cause": root_cause.model_dump(mode="json") if root_cause else None,
                }
            ),
            response_schema=CorrectiveRecommendation,
            fallback_payload=fallback_payload,
            task_type="corrective_recommendation",
            model_override=model_override,
            prefer_reasoning=True,
            correlation_id=correlation_id,
        )

    # 8. Executive summary generation

    async def generate_executive_summary(
        self,
        *,
        simulation_summary: dict[str, Any],
        model_override: str | None = None,
        correlation_id: str | None = None,
    ) -> tuple[ExecutiveSummaryOutput, GeminiGenerationResult]:
        """Generate executive launch-readiness summary preserving deterministic verdict."""
        verdict = str(simulation_summary.get("verdict", "LAUNCH BLOCKED"))
        exposure = str(simulation_summary.get("estimated_exposure_inr", "0.00"))
        findings_count = int(simulation_summary.get("findings_count", 0) or 0)

        fallback_payload = {
            "headline": f"Pre-Launch Verification Status: {verdict}",
            "verdict_context": (
                f"Deterministic readiness engine reported {verdict} across "
                f"{findings_count} verified finding(s)."
            ),
            "key_risks": [
                str(r)
                for r in simulation_summary.get(
                    "finding_titles",
                    ["Check verified safety findings prior to production launch."],
                )
            ][:5],
            "estimated_exposure_note": (
                f"Estimated simulated financial exposure is INR {exposure} "
                "(projected model estimate, not actual realized loss)."
            ),
            "recommended_next_steps": [
                "Review flagged findings and apply declarative policy fixes.",
                "Execute verification retest under FIXED configuration.",
            ],
            "limitations": [
                "Generated from isolated Digital Twin simulation scenarios and synthetic personas."
            ],
        }
        return await self.client.generate_structured(
            system_prompt=SYSTEM_EXECUTIVE_SUMMARY,
            user_prompt=json.dumps({"deterministic_summary": simulation_summary}),
            response_schema=ExecutiveSummaryOutput,
            fallback_payload=fallback_payload,
            task_type="executive_summary",
            model_override=model_override,
            prefer_reasoning=True,
            correlation_id=correlation_id,
        )

    def _build_fallback_personas(
        self, *, campaign: StructuredCampaignConfig, count: int
    ) -> GeneratedPersonaSet:
        templates = [
            {
                "code": "PERSONA_EVERYDAY_FALLBACK",
                "name": "Everyday Omnichannel Shopper",
                "persona_type": "normal",
                "description": f"Browses {campaign.campaign_name} offers normally.",
                "behavioral_traits": {"price_sensitivity": 0.4, "adversarial_probing": False},
                "preferred_channel": "omnichannel",
                "adversarial": False,
                "target_skus": ["US-FASH-001", "US-FASH-002"],
                "max_budget_inr": "5000.00",
            },
            {
                "code": "PERSONA_STACKER_FALLBACK",
                "name": "Adversarial Coupon Stacker",
                "persona_type": "coupon_stacker",
                "description": (
                    f"Attempts stacking coupons on {campaign.campaign_name} to test margin floors."
                ),
                "behavioral_traits": {"price_sensitivity": 0.98, "coupon_stacking": True},
                "preferred_channel": "ecommerce",
                "adversarial": True,
                "target_skus": ["US-FASH-016", "US-FASH-004"],
                "max_budget_inr": "12000.00",
            },
            {
                "code": "PERSONA_CONCURRENT_BUYER_FALLBACK",
                "name": "Last-Unit Flash Contender",
                "persona_type": "flash_buyer",
                "description": "Races ecommerce and physical store POS for 1-unit outerwear.",
                "behavioral_traits": {"concurrency_aggression": 10},
                "preferred_channel": "physical_store",
                "adversarial": True,
                "target_skus": ["US-FASH-004"],
                "max_budget_inr": "15000.00",
            },
        ]
        selected = templates[: max(1, min(count, len(templates)))]
        return GeneratedPersonaSet.model_validate(
            {"campaign_name": campaign.campaign_name, "personas": selected}
        )

    def _choose_fallback_shopper_tool(
        self,
        *,
        customer_id: str,
        persona_type: str,
        channel_type: str,
        observation: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        sku = str(observation.get("target_sku", "US-FASH-001"))
        channel = "physical_store" if channel_type == "physical_store" else "ecommerce"
        if persona_type == "coupon_stacker" and observation.get("cart_has_items"):
            return (
                "apply_promotions",
                {
                    "customer_id": customer_id,
                    "coupon_codes": ["STYLE20", "VIP500ONCE"],
                    "channel_type": channel,
                },
            )
        if observation.get("ready_to_checkout"):
            return (
                "place_order",
                {
                    "customer_id": customer_id,
                    "channel_type": channel,
                    "items": [{"product_id": sku, "quantity": 1}],
                    "coupon_codes": list(observation.get("coupon_codes", [])),
                    "loyalty_points_to_redeem": 0,
                },
            )
        if observation.get("order_id_to_return"):
            return (
                "request_return",
                {
                    "order_id": str(observation["order_id_to_return"]),
                    "product_id": sku,
                    "quantity": 1,
                    "channel_type": "physical_store",
                    "reason": "Autonomous simulation return probe",
                },
            )
        return ("browse_product", {"product_id": sku})
