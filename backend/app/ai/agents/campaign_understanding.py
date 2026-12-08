"""PART A: Gemini-powered Campaign Understanding Agent with ambiguity detection."""

import json
import re
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, model_validator

from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.prompts.templates import SYSTEM_CAMPAIGN_UNDERSTANDING
from backend.app.core.config import Settings, get_settings
from backend.app.domains.campaigns.parser import DeterministicRuleCampaignParser
from backend.app.domains.campaigns.schemas import (
    CampaignChannel,
    CampaignParseInput,
    StructuredCampaignConfig,
)

_PERCENT_MATCHES_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%", re.IGNORECASE)
_COUPON_CODE_RE = re.compile(
    r"\b(?:coupon|code)\s*(?:code)?\s*[:=]\s*([A-Z0-9_-]{2,64})\b",
    re.IGNORECASE,
)
_FIXED_MATCHES_RE = re.compile(
    r"(?:INR|Rs\.?)\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:INR|rupees)",
    re.IGNORECASE,
)
_ALL_CATEGORIES_HINT_RE = re.compile(
    r"\b(all products|all categories|sitewide|storewide|everything|entire catalog)\b",
    re.IGNORECASE,
)


def _num_json(val: Decimal | None) -> int | float | None:
    if val is None:
        return None
    return int(val) if val == val.to_integral_value() else float(val)


class CampaignUnderstandingRules(BaseModel):
    """Strict 9-part structured campaign extraction validated by Pydantic."""

    model_config = ConfigDict(extra="forbid")

    campaign_name: str = Field(..., min_length=1, max_length=255)
    discount_type: Literal["percentage", "fixed_amount"]
    discount_percentage: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    discount_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    eligible_products_categories: list[str] = Field(default_factory=list)
    eligible_product_skus: list[str] = Field(default_factory=list)
    applicable_channels: list[CampaignChannel] = Field(default_factory=list)
    minimum_cart_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    maximum_discount_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    coupon_stacking_allowed: bool = False
    coupon_code: str | None = Field(default=None, max_length=64)
    coupon_discount_type: Literal["percentage", "fixed_amount"] | None = None
    coupon_discount_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    coupon_eligibility: str | None = Field(default=None, max_length=500)
    coupon_max_uses: int | None = Field(default=None, ge=1)
    coupon_per_customer_limit: int | None = Field(default=None, ge=1)
    loyalty_eligible: bool = True
    loyalty_points_earned: int = Field(default=1, ge=0, le=100000)
    loyalty_redemption_conditions: str = Field(default="", max_length=1000)
    purchase_conditions: list[str] = Field(default_factory=list)
    refund_conditions: list[str] = Field(default_factory=list)
    campaign_restrictions: list[str] = Field(default_factory=list)
    channel_restrictions: list[CampaignChannel] = Field(default_factory=list)
    customer_eligibility: str = Field(default="", max_length=1000)
    promotion_priority: int = Field(default=1, ge=1, le=1000)
    rule_combinations: list[str] = Field(default_factory=list)
    currency: str = Field(default="INR", min_length=3, max_length=10)
    minimum_margin_percent: Decimal | None = Field(
        default=None, ge=Decimal("0"), le=Decimal("100")
    )

    @model_validator(mode="after")
    def validate_discount_consistency(self) -> "CampaignUnderstandingRules":
        if self.discount_type == "percentage" and self.discount_percentage is None:
            raise ValueError("discount_percentage is required when discount_type='percentage'.")
        if self.discount_type == "fixed_amount" and self.discount_amount is None:
            raise ValueError("discount_amount is required when discount_type='fixed_amount'.")
        return self

    @field_serializer(
        "discount_percentage",
        "discount_amount",
        "minimum_cart_value",
        "maximum_discount_amount",
        "coupon_discount_value",
        "minimum_margin_percent",
        when_used="json",
    )
    def serialize_decimals(self, val: Decimal | None) -> int | float | None:
        return _num_json(val)


class CampaignUnderstandingAgentOutput(BaseModel):
    """Schema returned by Gemini or deterministic analyzer prior to saving."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["parsed", "needs_clarification"]
    clarification_required: bool
    clarification_questions: list[str] = Field(default_factory=list)
    ambiguous_fields: list[str] = Field(default_factory=list)
    parsed_rules: CampaignUnderstandingRules | None = None

    @model_validator(mode="after")
    def validate_clarification_contract(self) -> "CampaignUnderstandingAgentOutput":
        if self.clarification_required:
            if not self.clarification_questions:
                raise ValueError(
                    "clarification_questions must be non-empty when clarification_required=True."
                )
            if self.status != "needs_clarification":
                raise ValueError(
                    "status must be 'needs_clarification' when clarification_required."
                )
        else:
            if self.parsed_rules is None:
                raise ValueError("parsed_rules must be provided when clarification_required=False.")
        return self


class CampaignUnderstandRequest(BaseModel):
    """Input payload for Campaign Understanding Agent review-before-save endpoint."""

    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(..., min_length=3, max_length=4000)
    campaign_name: str | None = Field(default=None, max_length=255)
    currency: str = Field(default="INR", min_length=3, max_length=10)


class CampaignUnderstandingResponse(BaseModel):
    """Full response returned to UI for review before persisting the campaign."""

    status: Literal["parsed", "needs_clarification"]
    clarification_required: bool
    clarification_questions: list[str]
    ambiguous_fields: list[str]
    parsed_rules: CampaignUnderstandingRules | None
    structured_config: StructuredCampaignConfig | None
    provider: str
    model: str
    usage: dict[str, Any] = Field(default_factory=dict)


class CampaignUnderstandingAgent:
    """Gemini-powered campaign brief analyzer refusing to invent missing or ambiguous rules."""

    _SYSTEM_PROMPT = (
        f"{SYSTEM_CAMPAIGN_UNDERSTANDING} "
        "Extract campaign_name, discount_type, discount_percentage/amount, "
        "eligible product categories/SKUs, applicable channels, minimum cart value, maximum "
        "discount, coupon code/discount/eligibility/usage limits/stacking, loyalty earn and "
        "redemption policy, channel/customer restrictions, promotion priority, and rule "
        "combinations. Use null or empty lists for details not stated; never invent coupon "
        "values, dates, eligibility, or limits. "
        "If discount value, discount type, or eligible scope is missing or contradictory, set "
        "status='needs_clarification', clarification_required=true, parsed_rules=null, and return "
        "specific clarification_questions instead of inventing rules."
    )

    def __init__(
        self,
        *,
        client: GeminiClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        if client is not None:
            self.client = client
        else:
            self.client = GeminiClient(GeminiConfig.from_settings(settings or get_settings()))
        self._base_parser = DeterministicRuleCampaignParser()

    async def understand(
        self,
        payload: CampaignUnderstandRequest,
        *,
        correlation_id: str | None = None,
    ) -> CampaignUnderstandingResponse:
        """Analyze plain-English campaign input for review before persistence."""
        deterministic_output = await self._deterministic_analyze(payload)
        raw_text = payload.prompt.strip()

        # If input is detectably ambiguous, do not allow invented rules even from external output.
        if deterministic_output.clarification_required:
            return CampaignUnderstandingResponse(
                status="needs_clarification",
                clarification_required=True,
                clarification_questions=deterministic_output.clarification_questions,
                ambiguous_fields=deterministic_output.ambiguous_fields,
                parsed_rules=None,
                structured_config=None,
                provider="guardrail_clarification",
                model="deterministic-ambiguity-guard",
                usage={},
            )

        agent_out, meta = await self.client.generate_structured(
            system_prompt=self._SYSTEM_PROMPT,
            user_prompt=json.dumps(
                {
                    "campaign_name": payload.campaign_name,
                    "currency": payload.currency,
                    "prompt": raw_text,
                }
            ),
            response_schema=CampaignUnderstandingAgentOutput,
            fallback_payload=deterministic_output.model_dump(mode="json"),
            task_type="campaign_understanding_agent",
            correlation_id=correlation_id,
        )

        structured_cfg: StructuredCampaignConfig | None = None
        if not agent_out.clarification_required and agent_out.parsed_rules is not None:
            r = agent_out.parsed_rules
            disc_val = (
                r.discount_percentage
                if r.discount_type == "percentage"
                else r.discount_amount
            ) or Decimal("0")
            structured_cfg = StructuredCampaignConfig(
                campaign_name=r.campaign_name,
                discount_type=r.discount_type,
                discount_value=disc_val,
                eligible_categories=list(r.eligible_products_categories),
                eligible_product_skus=list(r.eligible_product_skus),
                applicable_channels=list(r.applicable_channels),
                minimum_cart_value=r.minimum_cart_value,
                maximum_discount_amount=r.maximum_discount_amount,
                allow_loyalty_coupon=r.coupon_stacking_allowed,
                coupon_code=r.coupon_code,
                coupon_discount_type=r.coupon_discount_type,
                coupon_discount_value=r.coupon_discount_value,
                coupon_eligibility=r.coupon_eligibility,
                coupon_max_uses=r.coupon_max_uses,
                coupon_per_customer_limit=r.coupon_per_customer_limit,
                loyalty_points_enabled=r.loyalty_eligible,
                loyalty_points_earned=r.loyalty_points_earned,
                loyalty_redemption_conditions=r.loyalty_redemption_conditions,
                currency=r.currency,
                minimum_margin_percent=r.minimum_margin_percent,
                inventory_validation=True,
                price_validation=True,
                refund_points_reversal=self._infer_refund_reversal(r.refund_conditions),
                channel_restrictions=list(r.channel_restrictions),
                customer_eligibility=r.customer_eligibility,
                promotion_priority=r.promotion_priority,
                rule_combinations=list(r.rule_combinations),
            )

        return CampaignUnderstandingResponse(
            status=agent_out.status,
            clarification_required=agent_out.clarification_required,
            clarification_questions=agent_out.clarification_questions,
            ambiguous_fields=agent_out.ambiguous_fields,
            parsed_rules=agent_out.parsed_rules,
            structured_config=structured_cfg,
            provider=meta.provider,
            model=meta.model,
            usage=meta.usage,
        )

    async def _deterministic_analyze(
        self, payload: CampaignUnderstandRequest
    ) -> CampaignUnderstandingAgentOutput:
        text = payload.prompt.strip()
        lower = text.lower()
        ambiguous_fields: list[str] = []
        questions: list[str] = []

        # Extract optional "Name: description" prefix cleanly
        inferred_name = payload.campaign_name
        body_text = text
        if not inferred_name and ":" in text:
            prefix, remainder = text.split(":", maxsplit=1)
            if 2 <= len(prefix.strip()) <= 80 and remainder.strip():
                inferred_name = prefix.strip()
                body_text = remainder.strip()

        parsed_outcome = await self._base_parser.parse_campaign(
            CampaignParseInput(
                campaign_name=inferred_name,
                description=body_text,
                currency=payload.currency,
            )
        )
        cfg = parsed_outcome.config

        body_lower = body_text.lower()
        coupon_position = body_lower.find("coupon")
        percent_matches = list(_PERCENT_MATCHES_RE.finditer(body_text))
        coupon_percent_match = next(
            (
                match
                for match in percent_matches
                if coupon_position >= 0 and abs(match.start() - coupon_position) <= 48
            ),
            None,
        )
        pct_matches = [
            match.group(1)
            for match in percent_matches
            if coupon_percent_match is None or match.start() != coupon_percent_match.start()
        ]
        fixed_matches = [m[0] or m[1] for m in _FIXED_MATCHES_RE.findall(body_text)]
        coupon_code_match = _COUPON_CODE_RE.search(body_text)

        # Check ambiguous / contradictory discount specifications
        if len(pct_matches) > 1 and len(set(pct_matches)) > 1 and "margin" not in lower:
            ambiguous_fields.append("discount_percentage")
            questions.append(
                f"Multiple discount percentages were mentioned ({', '.join(pct_matches)}%). "
                "Which single discount applies?"
            )
        elif cfg.discount_value <= Decimal("0") and not fixed_matches and not pct_matches:
            ambiguous_fields.extend(["discount_type", "discount_percentage"])
            questions.append(
                "Please specify the exact discount percentage (e.g., 30% off) or fixed INR amount."
            )

        if not cfg.eligible_categories and not _ALL_CATEGORIES_HINT_RE.search(lower):
            ambiguous_fields.append("eligible_products_categories")
            questions.append(
                "Which product categories or SKUs are eligible "
                "(e.g., Jackets, Denim, or all products)?"
            )

        if (
            "either" in lower
            or "maybe" in lower
            or "tbd" in lower
            or "to be decided" in lower
        ):
            ambiguous_fields.append("campaign_conditions")
            questions.append(
                "Campaign contains tentative wording ('maybe'/'either'/'TBD'); "
                "please confirm final rules."
            )

        if ambiguous_fields:
            return CampaignUnderstandingAgentOutput(
                status="needs_clarification",
                clarification_required=True,
                clarification_questions=questions,
                ambiguous_fields=list(dict.fromkeys(ambiguous_fields)),
                parsed_rules=None,
            )

        purchase_conditions: list[str] = []
        if cfg.eligible_categories:
            purchase_conditions.append(
                f"Applicable to categories: {', '.join(cfg.eligible_categories)}"
            )
        else:
            purchase_conditions.append("Applicable across active retail catalog")
        if cfg.loyalty_points_enabled:
            purchase_conditions.append("Customers earn loyalty points on eligible purchases")
        if cfg.allow_loyalty_coupon:
            purchase_conditions.append("Additional loyalty coupon allowed during checkout")

        refund_conditions: list[str] = []
        if "refund" in lower:
            if cfg.refund_points_reversal:
                refund_conditions.append("Refunds must reverse loyalty points earned on purchase")
            else:
                refund_conditions.append("Refunds do not reverse loyalty points earned")

        restrictions: list[str] = []
        if "selected" in lower and cfg.eligible_categories:
            restrictions.append(
                f"Restricted to selected items in {', '.join(cfg.eligible_categories)}"
            )
        if not cfg.allow_loyalty_coupon:
            restrictions.append("Loyalty coupon stacking is disabled")
        if cfg.minimum_margin_percent is None:
            restrictions.append("Minimum margin floor unspecified in campaign brief")
        else:
            restrictions.append(
                f"Minimum net margin floor enforced at {cfg.minimum_margin_percent}%"
            )

        rules = CampaignUnderstandingRules(
            campaign_name=cfg.campaign_name,
            discount_type=cfg.discount_type,
            discount_percentage=cfg.discount_value if cfg.discount_type == "percentage" else None,
            discount_amount=cfg.discount_value if cfg.discount_type == "fixed_amount" else None,
            eligible_products_categories=list(cfg.eligible_categories),
            eligible_product_skus=[],
            applicable_channels=[],
            minimum_cart_value=None,
            maximum_discount_amount=None,
            coupon_stacking_allowed=cfg.allow_loyalty_coupon,
            coupon_code=coupon_code_match.group(1).upper() if coupon_code_match else None,
            coupon_discount_type="percentage" if coupon_percent_match else None,
            coupon_discount_value=(
                Decimal(coupon_percent_match.group(1)) if coupon_percent_match else None
            ),
            coupon_eligibility="loyalty members" if "loyalty" in lower else None,
            coupon_max_uses=None,
            coupon_per_customer_limit=None,
            loyalty_eligible=cfg.loyalty_points_enabled,
            loyalty_points_earned=1,
            loyalty_redemption_conditions="",
            purchase_conditions=purchase_conditions,
            refund_conditions=refund_conditions,
            campaign_restrictions=restrictions,
            channel_restrictions=[],
            customer_eligibility="",
            promotion_priority=1,
            rule_combinations=[],
            currency=cfg.currency,
            minimum_margin_percent=cfg.minimum_margin_percent,
        )
        return CampaignUnderstandingAgentOutput(
            status="parsed",
            clarification_required=False,
            clarification_questions=[],
            ambiguous_fields=[],
            parsed_rules=rules,
        )

    def _infer_refund_reversal(self, refund_conditions: list[str]) -> bool:
        joined = " ".join(refund_conditions).lower()
        if "do not reverse" in joined or "without reversing" in joined:
            return False
        return True
