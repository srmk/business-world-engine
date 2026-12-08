"""Campaign management application service backed by SQLite."""

import re
import uuid
from decimal import Decimal
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.app.database.base import utc_now
from backend.app.domains.campaigns.parser import (
    CampaignParserInterface,
    DeterministicRuleCampaignParser,
)
from backend.app.domains.campaigns.schemas import (
    CampaignCreateRequest,
    CampaignDetailResponse,
    CampaignParseInput,
    CampaignParseOutcome,
    CampaignStatus,
    CampaignStatusUpdateRequest,
    CampaignUpdateRequest,
    StructuredCampaignConfig,
)
from backend.app.domains.promotions.models import Campaign, CampaignRule
from backend.app.domains.retailers.lookup import DEFAULT_RETAILER_CODE, resolve_retailer
from backend.app.schemas.catalog import CampaignRuleSummary

logger = structlog.get_logger(__name__)

_SLUG_RE = re.compile(r"[^A-Z0-9]+")


def build_campaign_rule_specs(config: StructuredCampaignConfig) -> tuple[dict[str, Any], ...]:
    """Build deterministic CampaignRule rows derived strictly from a validated config."""
    categories_text = (
        ", ".join(config.eligible_categories)
        if config.eligible_categories
        else "All categories"
    )
    margin_text = (
        f"{config.minimum_margin_percent}%"
        if config.minimum_margin_percent is not None
        else "unspecified (null)"
    )
    discount_label = (
        f"{config.discount_value}% off"
        if config.discount_type == "percentage"
        else f"{config.currency} {config.discount_value} off"
    )
    return (
        {
            "rule_code": "RULE_OFFER_DISCOUNT",
            "rule_type": "discount_offer",
            "description": f"Apply {discount_label} across [{categories_text}].",
            "rule_config": {
                "discount_type": config.discount_type,
                "discount_value": config.model_dump(mode="json")["discount_value"],
                "eligible_categories": list(config.eligible_categories),
                "currency": config.currency,
            },
            "priority": 1,
        },
        {
            "rule_code": "RULE_LOYALTY_AND_COUPONS",
            "rule_type": "loyalty_coupon_policy",
            "description": (
                f"Loyalty coupon stacking={config.allow_loyalty_coupon}, "
                f"loyalty earn={config.loyalty_points_enabled}, "
                f"refund points reversal={config.refund_points_reversal}."
            ),
            "rule_config": {
                "allow_loyalty_coupon": config.allow_loyalty_coupon,
                "loyalty_points_enabled": config.loyalty_points_enabled,
                "refund_points_reversal": config.refund_points_reversal,
            },
            "priority": 2,
        },
        {
            "rule_code": "RULE_CHECKOUT_VALIDATIONS",
            "rule_type": "checkout_validation",
            "description": (
                f"Inventory check={config.inventory_validation}, "
                f"price validation={config.price_validation}, "
                f"minimum margin floor={margin_text}."
            ),
            "rule_config": {
                "inventory_validation": config.inventory_validation,
                "price_validation": config.price_validation,
                "minimum_margin_percent": config.model_dump(mode="json")[
                    "minimum_margin_percent"
                ],
            },
            "priority": 3,
        },
    )


def _slugify_code(name: str) -> str:
    slug = _SLUG_RE.sub("-", name.strip().upper()).strip("-")
    return (slug[:48] or "CAMPAIGN").strip("-")


class CampaignService:
    """Create, parse, list, edit, activate, and inspect campaigns stored in SQLite."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        parser: CampaignParserInterface | None = None,
    ) -> None:
        self.session = session
        self.parser: CampaignParserInterface = parser or DeterministicRuleCampaignParser()

    async def parse_preview(
        self,
        payload: CampaignParseInput,
    ) -> CampaignParseOutcome:
        """Convert plain-English campaign text into validated structured rules without saving."""
        outcome = await self.parser.parse_campaign(payload)
        validated = StructuredCampaignConfig.model_validate(outcome.config.model_dump())
        return CampaignParseOutcome(
            config=validated,
            parser_provider=outcome.parser_provider,
            warnings=outcome.warnings,
        )

    async def create_campaign(
        self,
        payload: CampaignCreateRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> CampaignDetailResponse:
        """Parse a plain-English campaign brief and store campaign + rules in SQLite."""
        retailer = await resolve_retailer(self.session, retailer_code)

        if payload.structured_config is not None:
            config = StructuredCampaignConfig.model_validate(
                payload.structured_config.model_dump()
            )
            parser_provider = "manual_override"
        else:
            parsed = await self.parse_preview(
                CampaignParseInput(
                    campaign_name=payload.name,
                    description=payload.description,
                    currency=retailer.currency,
                )
            )
            config = parsed.config
            parser_provider = parsed.parser_provider

        base_code = (
            payload.code.strip().upper()
            if payload.code
            else _slugify_code(config.campaign_name or payload.name)
        )
        resolved_code = await self._resolve_unique_code(
            retailer.id,
            base_code=base_code,
            strict_explicit=payload.code is not None,
        )

        campaign = Campaign(
            retailer_id=retailer.id,
            code=resolved_code,
            name=payload.name.strip(),
            description=payload.description.strip(),
            campaign_type=payload.campaign_type.strip(),
            status=payload.status,
            allow_stacking=config.allow_loyalty_coupon,
            max_discount_pct=(
                config.discount_value
                if config.discount_type == "percentage"
                else Decimal("100.00")
            ),
            min_margin_floor_pct=(
                config.minimum_margin_percent
                if config.minimum_margin_percent is not None
                else Decimal("0.00")
            ),
            structured_config=config.model_dump(mode="json"),
            parser_provider=parser_provider,
            starts_at=payload.starts_at,
            ends_at=payload.ends_at,
        )
        self.session.add(campaign)
        await self.session.flush()

        await self._sync_campaign_rules(campaign=campaign, config=config)
        await self.session.commit()

        logger.info(
            "campaign.created",
            retailer_code=retailer.code,
            campaign_code=campaign.code,
            status=campaign.status,
            parser_provider=parser_provider,
        )
        return await self.get_campaign(campaign.id, retailer_code=retailer.code)

    async def list_campaigns(
        self,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
        status: CampaignStatus | None = None,
    ) -> list[CampaignDetailResponse]:
        """List campaigns ordered deterministically by code."""
        retailer = await resolve_retailer(self.session, retailer_code)
        stmt = (
            select(Campaign)
            .options(selectinload(Campaign.rules))
            .where(Campaign.retailer_id == retailer.id)
        )
        if status is not None:
            stmt = stmt.where(Campaign.status == status)
        rows = list((await self.session.scalars(stmt.order_by(Campaign.code.asc()))).all())
        return [self._to_detail_schema(row) for row in rows]

    async def get_campaign(
        self,
        campaign_ref: str | uuid.UUID,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> CampaignDetailResponse:
        """Retrieve a single campaign and its structured rules by UUID or code."""
        retailer = await resolve_retailer(self.session, retailer_code)
        campaign = await self._load_campaign(retailer.id, campaign_ref)
        return self._to_detail_schema(campaign)

    async def update_campaign(
        self,
        campaign_ref: str | uuid.UUID,
        payload: CampaignUpdateRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> CampaignDetailResponse:
        """Update campaign metadata, plain-English brief, and structured campaign rules."""
        retailer = await resolve_retailer(self.session, retailer_code)
        campaign = await self._load_campaign(retailer.id, campaign_ref)

        if payload.name is not None:
            campaign.name = payload.name.strip()
        if payload.description is not None:
            campaign.description = payload.description.strip()
        if payload.campaign_type is not None:
            campaign.campaign_type = payload.campaign_type.strip()
        if payload.status is not None:
            campaign.status = payload.status
        if "starts_at" in payload.model_fields_set:
            campaign.starts_at = payload.starts_at
        if "ends_at" in payload.model_fields_set:
            campaign.ends_at = payload.ends_at

        next_config: StructuredCampaignConfig | None = None
        if payload.structured_config is not None:
            next_config = StructuredCampaignConfig.model_validate(
                payload.structured_config.model_dump()
            )
            campaign.parser_provider = "manual_override"
        elif payload.reparse_from_description:
            parsed = await self.parse_preview(
                CampaignParseInput(
                    campaign_name=campaign.name,
                    description=campaign.description,
                    currency=retailer.currency,
                )
            )
            next_config = parsed.config
            campaign.parser_provider = parsed.parser_provider
        elif payload.name is not None and campaign.structured_config:
            existing_cfg = dict(campaign.structured_config)
            existing_cfg["campaign_name"] = campaign.name
            next_config = StructuredCampaignConfig.model_validate(existing_cfg)

        if next_config is not None:
            campaign.allow_stacking = next_config.allow_loyalty_coupon
            campaign.max_discount_pct = (
                next_config.discount_value
                if next_config.discount_type == "percentage"
                else Decimal("100.00")
            )
            campaign.min_margin_floor_pct = (
                next_config.minimum_margin_percent
                if next_config.minimum_margin_percent is not None
                else Decimal("0.00")
            )
            campaign.structured_config = next_config.model_dump(mode="json")
            await self._sync_campaign_rules(campaign=campaign, config=next_config)

        campaign.updated_at = utc_now()
        await self.session.commit()

        logger.info(
            "campaign.updated",
            retailer_code=retailer.code,
            campaign_code=campaign.code,
            status=campaign.status,
        )
        return await self.get_campaign(campaign.id, retailer_code=retailer.code)

    async def update_campaign_status(
        self,
        campaign_ref: str | uuid.UUID,
        payload: CampaignStatusUpdateRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> CampaignDetailResponse:
        """Activate, pause, archive, or revert a campaign to draft."""
        retailer = await resolve_retailer(self.session, retailer_code)
        campaign = await self._load_campaign(retailer.id, campaign_ref)

        if campaign.status == "archived" and payload.status == "active":
            raise ValidationAppError(
                message="Archived campaigns cannot be directly activated; revert to draft first.",
                code="INVALID_CAMPAIGN_TRANSITION",
            )

        campaign.status = payload.status
        campaign.updated_at = utc_now()
        await self.session.commit()

        logger.info(
            "campaign.status_updated",
            retailer_code=retailer.code,
            campaign_code=campaign.code,
            status=campaign.status,
        )
        return await self.get_campaign(campaign.id, retailer_code=retailer.code)

    async def _resolve_unique_code(
        self,
        retailer_id: uuid.UUID,
        *,
        base_code: str,
        strict_explicit: bool,
    ) -> str:
        existing = await self.session.scalar(
            select(Campaign).where(
                Campaign.retailer_id == retailer_id,
                Campaign.code == base_code,
            )
        )
        if existing is None:
            return base_code
        if strict_explicit:
            raise ConflictError(
                message=f"Campaign code '{base_code}' already exists.",
                code="CAMPAIGN_CODE_EXISTS",
            )
        suffix = uuid.uuid4().hex[:6].upper()
        return f"{base_code[:55]}-{suffix}"

    async def _sync_campaign_rules(
        self,
        *,
        campaign: Campaign,
        config: StructuredCampaignConfig,
    ) -> None:
        existing_rules = list(
            (
                await self.session.scalars(
                    select(CampaignRule).where(CampaignRule.campaign_id == campaign.id)
                )
            ).all()
        )
        existing_by_code = {rule.rule_code: rule for rule in existing_rules}
        now = utc_now()

        for spec in build_campaign_rule_specs(config):
            rule_code = str(spec["rule_code"])
            existing = existing_by_code.get(rule_code)
            if existing is not None:
                existing.rule_type = str(spec["rule_type"])
                existing.description = str(spec["description"])
                existing.rule_config = dict(spec["rule_config"])
                existing.priority = int(spec["priority"])
                existing.is_active = True
                existing.updated_at = now
            else:
                self.session.add(
                    CampaignRule(
                        campaign_id=campaign.id,
                        retailer_id=campaign.retailer_id,
                        rule_code=rule_code,
                        rule_type=str(spec["rule_type"]),
                        description=str(spec["description"]),
                        rule_config=dict(spec["rule_config"]),
                        priority=int(spec["priority"]),
                        is_active=True,
                    )
                )
        await self.session.flush()

    async def _load_campaign(
        self, retailer_id: uuid.UUID, campaign_ref: str | uuid.UUID
    ) -> Campaign:
        parsed_uuid: uuid.UUID | None
        if isinstance(campaign_ref, uuid.UUID):
            parsed_uuid = campaign_ref
        else:
            try:
                parsed_uuid = uuid.UUID(str(campaign_ref))
            except ValueError:
                parsed_uuid = None

        stmt = (
            select(Campaign)
            .execution_options(populate_existing=True)
            .options(selectinload(Campaign.rules))
            .where(Campaign.retailer_id == retailer_id)
        )
        if parsed_uuid is not None:
            stmt = stmt.where(Campaign.id == parsed_uuid)
        else:
            stmt = stmt.where(Campaign.code == str(campaign_ref).strip().upper())

        campaign = await self.session.scalar(stmt)
        if campaign is None:
            raise NotFoundError(
                message=f"Campaign '{campaign_ref}' not found.",
                code="CAMPAIGN_NOT_FOUND",
            )
        return campaign

    def _to_detail_schema(self, campaign: Campaign) -> CampaignDetailResponse:
        structured: StructuredCampaignConfig | None = None
        if campaign.structured_config:
            structured = StructuredCampaignConfig.model_validate(campaign.structured_config)

        ordered_rules = sorted(campaign.rules, key=lambda r: (r.priority, r.rule_code))
        return CampaignDetailResponse(
            id=campaign.id,
            code=campaign.code,
            name=campaign.name,
            description=campaign.description,
            campaign_type=campaign.campaign_type,
            status=campaign.status,
            allow_stacking=campaign.allow_stacking,
            max_discount_pct=campaign.max_discount_pct,
            min_margin_floor_pct=campaign.min_margin_floor_pct,
            structured_config=structured,
            parser_provider=campaign.parser_provider,
            starts_at=campaign.starts_at,
            ends_at=campaign.ends_at,
            created_at=campaign.created_at,
            updated_at=campaign.updated_at,
            rules=[CampaignRuleSummary.model_validate(rule) for rule in ordered_rules],
        )
