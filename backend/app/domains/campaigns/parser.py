"""Campaign parsing service interface (Protocol) and deterministic / Gemini adapters."""

import json
import re
from decimal import Decimal
from typing import Protocol

from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.prompts.templates import SYSTEM_CAMPAIGN_UNDERSTANDING
from backend.app.core.config import Settings, get_settings
from backend.app.domains.campaigns.schemas import (
    CampaignDiscountType,
    CampaignParseInput,
    CampaignParseOutcome,
    StructuredCampaignConfig,
)

DEFAULT_CAMPAIGN_NAME = "Weekend Sale"
DEFAULT_CAMPAIGN_DESCRIPTION = (
    "Offer 30% off selected jackets during the weekend. "
    "Customers can additionally apply available loyalty coupons. "
    "Customers earn loyalty points for eligible purchases. "
    "Refunds must reverse the loyalty points earned."
)

_PERCENT_OFF_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*(?:off|discount)?", re.IGNORECASE)
_FIXED_AMOUNT_RE = re.compile(
    r"(?:INR|Rs\.?)\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:INR|rupees)\s*(?:off|discount)",
    re.IGNORECASE,
)
_MIN_MARGIN_RE = re.compile(
    r"min(?:imum)?\s+margin(?:\s+floor|\s+percent(?:age)?)?\s*(?:of|at|:|=)?\s*(\d+(?:\.\d+)?)\s*%",
    re.IGNORECASE,
)

_CATEGORY_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("jackets", "Jackets"),
    ("jacket", "Jackets"),
    ("outerwear", "Outerwear"),
    ("denim", "Denim"),
    ("jeans", "Denim"),
    ("dresses", "Dresses"),
    ("dress", "Dresses"),
    ("footwear", "Footwear"),
    ("sneakers", "Footwear"),
    ("boots", "Footwear"),
    ("ethnic wear", "Ethnic Wear"),
    ("kurta", "Ethnic Wear"),
    ("anarkali", "Ethnic Wear"),
    ("shirts", "Shirts & Tops"),
    ("tops", "Shirts & Tops"),
    ("polo", "Shirts & Tops"),
    ("activewear", "Activewear"),
    ("hoodie", "Activewear"),
    ("leggings", "Activewear"),
    ("handbags", "Handbags"),
    ("tote", "Handbags"),
    ("accessories", "Accessories"),
    ("scarf", "Accessories"),
    ("sunglasses", "Accessories"),
    ("knitwear", "Knitwear"),
    ("pullover", "Knitwear"),
    ("sweater", "Knitwear"),
    ("trousers", "Trousers"),
    ("chinos", "Trousers"),
)


class CampaignParserInterface(Protocol):
    """Provider-agnostic interface for converting plain-English campaign briefs into schemas."""

    async def parse_campaign(self, payload: CampaignParseInput) -> CampaignParseOutcome:
        """Parse a natural-language campaign description into validated structured rules."""
        ...


class DeterministicRuleCampaignParser:
    """Offline rule-based CampaignParserInterface producing Pydantic-validated JSON."""

    provider_name: str = "deterministic_rule_parser"

    async def parse_campaign(self, payload: CampaignParseInput) -> CampaignParseOutcome:
        text = payload.description.strip()
        lower = text.lower()
        warnings: list[str] = []

        campaign_name = (
            payload.campaign_name.strip()
            if payload.campaign_name and payload.campaign_name.strip()
            else self._infer_name(text)
        )

        # Extract discount value & type (ignore minimum margin percentage matches)
        text_without_margin = _MIN_MARGIN_RE.sub("", text)
        discount_type: CampaignDiscountType = "percentage"
        discount_value = Decimal("0")

        pct_match = _PERCENT_OFF_RE.search(text_without_margin)
        fixed_match = _FIXED_AMOUNT_RE.search(text_without_margin)
        if pct_match is not None:
            discount_type = "percentage"
            discount_value = Decimal(pct_match.group(1))
        elif fixed_match is not None:
            discount_type = "fixed_amount"
            amount_str = fixed_match.group(1) or fixed_match.group(2)
            discount_value = Decimal(amount_str)
        else:
            warnings.append("No explicit discount amount found in description; defaulted to 0.")

        # Eligible categories
        categories: list[str] = []
        seen_cats: set[str] = set()
        for keyword, canonical_category in _CATEGORY_KEYWORDS:
            if re.search(rf"\b{re.escape(keyword)}\b", lower):
                if canonical_category not in seen_cats:
                    seen_cats.add(canonical_category)
                    categories.append(canonical_category)

        # Loyalty coupon stacking permission
        disallow_coupon = any(
            phrase in lower
            for phrase in (
                "no loyalty coupon",
                "without loyalty coupon",
                "cannot apply loyalty",
                "cannot apply available loyalty",
                "no coupon stacking",
                "disable loyalty coupon",
                "do not allow loyalty coupon",
            )
        )
        allow_coupon_positive = any(
            phrase in lower
            for phrase in (
                "loyalty coupon",
                "additionally apply",
                "stack loyalty",
                "combine with loyalty",
            )
        )
        allow_loyalty_coupon = not disallow_coupon and allow_coupon_positive

        # Loyalty points earn
        disable_earn = any(
            phrase in lower
            for phrase in (
                "no loyalty points",
                "without loyalty points",
                "do not earn loyalty",
                "disable loyalty points",
            )
        )
        loyalty_points_enabled = not disable_earn

        # Currency detection
        currency = payload.currency.upper()
        if "usd" in lower or "$" in text:
            currency = "USD"
        elif "eur" in lower:
            currency = "EUR"
        elif "inr" in lower or "rs" in lower or "rupee" in lower:
            currency = "INR"

        # Minimum margin floor (remains None if not explicitly specified in brief)
        min_margin_match = _MIN_MARGIN_RE.search(text)
        minimum_margin_percent: Decimal | None = (
            Decimal(min_margin_match.group(1)) if min_margin_match is not None else None
        )
        if minimum_margin_percent is None:
            warnings.append(
                "Campaign description did not specify minimum_margin_percent (left null)."
            )

        # Inventory & price validation flags (enabled unless explicitly disabled)
        inventory_validation = not any(
            phrase in lower
            for phrase in ("skip inventory", "no inventory validation", "disable inventory")
        )
        price_validation = not any(
            phrase in lower
            for phrase in (
                "skip price validation",
                "no price validation",
                "disable price validation",
            )
        )

        # Refund loyalty reversal policy
        disable_reversal = any(
            phrase in lower
            for phrase in (
                "no loyalty reversal",
                "without reversing loyalty",
                "do not reverse loyalty",
                "keep loyalty points on refund",
            )
        )
        refund_points_reversal = not disable_reversal

        config = StructuredCampaignConfig(
            campaign_name=campaign_name,
            discount_type=discount_type,
            discount_value=discount_value,
            eligible_categories=categories,
            allow_loyalty_coupon=allow_loyalty_coupon,
            loyalty_points_enabled=loyalty_points_enabled,
            currency=currency,
            minimum_margin_percent=minimum_margin_percent,
            inventory_validation=inventory_validation,
            price_validation=price_validation,
            refund_points_reversal=refund_points_reversal,
        )
        return CampaignParseOutcome(
            config=config,
            parser_provider=self.provider_name,
            warnings=warnings,
        )

    def _infer_name(self, description: str) -> str:
        first_sentence = description.split(".", maxsplit=1)[0].strip()
        if len(first_sentence) <= 60 and first_sentence:
            return first_sentence
        return "Untitled Promotional Campaign"


class GeminiCampaignParserAdapter:
    """CampaignParserInterface integrating GeminiClient with strict Pydantic validation."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        gemini_client: GeminiClient | None = None,
        fallback_parser: CampaignParserInterface | None = None,
    ) -> None:
        resolved = settings or get_settings()
        self.gemini_client = gemini_client or GeminiClient(GeminiConfig.from_settings(resolved))
        self.fallback_parser: CampaignParserInterface = (
            fallback_parser or DeterministicRuleCampaignParser()
        )

    async def parse_campaign(self, payload: CampaignParseInput) -> CampaignParseOutcome:
        fallback = await self.fallback_parser.parse_campaign(payload)
        fallback_json = fallback.config.model_dump(mode="json")

        user_prompt = json.dumps(
            {
                "campaign_name": payload.campaign_name,
                "currency": payload.currency,
                "description": payload.description,
            }
        )
        parsed_config, meta = await self.gemini_client.generate_structured(
            system_prompt=SYSTEM_CAMPAIGN_UNDERSTANDING,
            user_prompt=user_prompt,
            response_schema=StructuredCampaignConfig,
            fallback_payload=fallback_json,
            task_type="campaign_understanding",
        )
        provider = (
            f"gemini:{meta.model}"
            if meta.provider == "google_gemini"
            else "gemini_deterministic_fallback"
        )
        return CampaignParseOutcome(
            config=parsed_config,
            parser_provider=provider,
            warnings=fallback.warnings,
        )
