"""Campaign management application service backed by SQLite."""

import re
import uuid
from decimal import ROUND_HALF_UP, Decimal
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
    CampaignRiskItem,
    CampaignStatus,
    CampaignStatusUpdateRequest,
    CampaignUpdateRequest,
    CampaignValidationRequest,
    CampaignValidationResponse,
    StructuredCampaignConfig,
)
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign, CampaignRule, Coupon, Promotion
from backend.app.domains.retailers.lookup import DEFAULT_RETAILER_CODE, resolve_retailer
from backend.app.domains.retailers.models import Store
from backend.app.schemas.catalog import CampaignRuleSummary

logger = structlog.get_logger(__name__)

_SLUG_RE = re.compile(r"[^A-Z0-9]+")


def build_campaign_rule_specs(config: StructuredCampaignConfig) -> tuple[dict[str, Any], ...]:
    """Build deterministic CampaignRule rows derived strictly from a validated config."""
    categories_text = (
        ", ".join(config.eligible_categories) if config.eligible_categories else "All categories"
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
                "eligible_product_skus": list(config.eligible_product_skus),
                "minimum_cart_value": config.model_dump(mode="json")["minimum_cart_value"],
                "maximum_discount_amount": config.model_dump(mode="json")[
                    "maximum_discount_amount"
                ],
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
                "coupon_code": config.coupon_code,
                "coupon_discount_type": config.coupon_discount_type,
                "coupon_discount_value": config.model_dump(mode="json")["coupon_discount_value"],
                "coupon_eligibility": config.coupon_eligibility,
                "coupon_max_uses": config.coupon_max_uses,
                "coupon_per_customer_limit": config.coupon_per_customer_limit,
                "loyalty_points_enabled": config.loyalty_points_enabled,
                "loyalty_points_earned": config.loyalty_points_earned,
                "loyalty_redemption_conditions": config.loyalty_redemption_conditions,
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
                "minimum_margin_percent": config.model_dump(mode="json")["minimum_margin_percent"],
                "applicable_channels": list(config.applicable_channels),
                "channel_restrictions": list(config.channel_restrictions),
                "customer_eligibility": config.customer_eligibility,
                "promotion_priority": config.promotion_priority,
                "rule_combinations": list(config.rule_combinations),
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

    async def validate_configuration(
        self,
        payload: CampaignValidationRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> CampaignValidationResponse:
        """Check campaign structure and price risks using the retailer's current catalog."""
        retailer = await resolve_retailer(self.session, retailer_code)
        config = payload.structured_config
        products = list(
            (
                await self.session.scalars(
                    select(Product).where(
                        Product.retailer_id == retailer.id,
                        Product.is_active.is_(True),
                    )
                )
            ).all()
        )
        available_channels = set(
            (
                await self.session.scalars(
                    select(Store.channel_type).where(
                        Store.retailer_id == retailer.id,
                        Store.is_active.is_(True),
                    )
                )
            ).all()
        )
        selected_channels = set(config.applicable_channels) or available_channels
        unsupported_channels = sorted(selected_channels - available_channels)
        risks: list[CampaignRiskItem] = []
        checks = [
            "Campaign fields passed strict schema validation.",
            (
                "Evaluation used current selling price and unit cost from this retailer's "
                "active catalog."
            ),
        ]

        if unsupported_channels:
            risks.append(
                CampaignRiskItem(
                    code="CHANNEL_NOT_CONFIGURED",
                    severity="warning",
                    message=(
                        "One or more selected channels are not configured for this retailer: "
                        + ", ".join(unsupported_channels)
                    ),
                    basis=(
                        f"Configured channels: {', '.join(sorted(available_channels)) or 'none'}."
                    ),
                )
            )

        eligible_products = [
            product
            for product in products
            if not (config.eligible_categories or config.eligible_product_skus)
            or product.category in config.eligible_categories
            or product.sku in config.eligible_product_skus
        ]
        if not eligible_products:
            risks.append(
                CampaignRiskItem(
                    code="NO_MATCHING_PRODUCTS",
                    severity="warning",
                    message="The selected categories and SKUs match no active retailer products.",
                    basis="Product matching used exact category and SKU values from the catalog.",
                )
            )

        if config.allow_loyalty_coupon:
            risks.append(
                CampaignRiskItem(
                    code="DISCOUNT_STACKING_ALLOWED",
                    severity="warning",
                    message=(
                        "The campaign allows its loyalty coupon to combine with the main offer."
                    ),
                    basis="Based on the saved coupon-stacking rule.",
                )
            )
        if config.loyalty_points_enabled and not config.refund_points_reversal:
            risks.append(
                CampaignRiskItem(
                    code="LOYALTY_REFUND_REVERSAL_DISABLED",
                    severity="warning",
                    message=(
                        "Loyalty points are earned, but the campaign does not reverse them "
                        "on refunds."
                    ),
                    basis="Based on the saved loyalty earn and refund-reversal rules.",
                )
            )

        below_cost_products: list[str] = []
        for product in eligible_products:
            price = product.current_selling_price
            main_discount = self._discount_amount(
                price, config.discount_type, config.discount_value
            )
            coupon_discount = Decimal("0.00")
            if (
                config.allow_loyalty_coupon
                and config.coupon_discount_type is not None
                and config.coupon_discount_value is not None
            ):
                remaining = max(Decimal("0.00"), price - main_discount)
                coupon_discount = self._discount_amount(
                    remaining,
                    config.coupon_discount_type,
                    config.coupon_discount_value,
                )
            total_discount = main_discount + coupon_discount
            if config.maximum_discount_amount is not None:
                total_discount = min(total_discount, config.maximum_discount_amount)
            final_price = max(Decimal("0.00"), price - total_discount)
            if final_price < product.cost_price:
                below_cost_products.append(
                    f"{product.sku} ({retailer.currency} {final_price:.2f} vs cost "
                    f"{retailer.currency} {product.cost_price:.2f})"
                )

        if below_cost_products:
            risks.append(
                CampaignRiskItem(
                    code="POTENTIAL_BELOW_COST_PRICE",
                    severity="critical",
                    message=(
                        "The configured discounts may reduce the selling price below product cost."
                    ),
                    basis="Estimated per unit from current catalog prices: "
                    + "; ".join(below_cost_products[:10])
                    + ".",
                )
            )

        if config.minimum_cart_value is not None:
            checks.append(
                "Minimum cart value is configured; cart eligibility is evaluated at checkout."
            )
        if config.coupon_code and config.coupon_discount_value is None:
            risks.append(
                CampaignRiskItem(
                    code="COUPON_VALUE_UNSPECIFIED",
                    severity="warning",
                    message="A coupon code is configured without a discount value.",
                    basis="The coupon rule is incomplete, so its price impact was not evaluated.",
                )
            )
        checks.append(
            "This pre-check does not issue a READY/BLOCKED verdict; run a simulation for "
            "safety findings."
        )
        return CampaignValidationResponse(
            configuration_valid=True,
            checks=checks,
            risks=risks,
            evaluated_product_count=len(eligible_products),
        )

    @staticmethod
    def _discount_amount(
        price: Decimal,
        discount_type: str,
        discount_value: Decimal,
    ) -> Decimal:
        raw = (
            price * discount_value / Decimal("100")
            if discount_type == "percentage"
            else discount_value
        )
        return min(
            price,
            max(Decimal("0.00"), raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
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
            config = StructuredCampaignConfig.model_validate(payload.structured_config.model_dump())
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
                config.discount_value if config.discount_type == "percentage" else Decimal("100.00")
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
        await self.sync_campaign_promotions(campaign=campaign, config=config)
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
            await self.sync_campaign_promotions(campaign=campaign, config=next_config)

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
        promotions = list(
            (
                await self.session.scalars(
                    select(Promotion).where(Promotion.campaign_id == campaign.id)
                )
            ).all()
        )
        for promotion in promotions:
            promotion.is_active = payload.status not in {"paused", "archived"}
            coupons = list(
                (
                    await self.session.scalars(
                        select(Coupon).where(Coupon.promotion_id == promotion.id)
                    )
                ).all()
            )
            for coupon in coupons:
                coupon.is_active = promotion.is_active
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

    async def sync_campaign_promotions(
        self,
        *,
        campaign: Campaign,
        config: StructuredCampaignConfig,
    ) -> None:
        """Persist the campaign's declarative offers and coupon in the simulation catalog."""
        campaign_code = campaign.code[:48]
        base_promotion_code = f"{campaign_code}-OFFER"
        loyalty_promotion_code = f"{campaign_code}-LOYALTY"
        base_coupon_code = f"{campaign_code}-BASE"
        active = campaign.status not in {"paused", "archived"}
        channel = config.applicable_channels[0] if len(config.applicable_channels) == 1 else "all"

        base_promotion = await self.session.scalar(
            select(Promotion).where(
                Promotion.retailer_id == campaign.retailer_id,
                Promotion.code == base_promotion_code,
            )
        )
        if base_promotion is None:
            base_promotion = Promotion(
                retailer_id=campaign.retailer_id,
                campaign_id=campaign.id,
                code=base_promotion_code,
                name=f"{campaign.name} offer",
                discount_type=config.discount_type,
                discount_value=config.discount_value,
                stackable=config.allow_loyalty_coupon,
                priority=config.promotion_priority,
                applicable_channel=channel,
                starts_at=campaign.starts_at,
                ends_at=campaign.ends_at,
                is_active=active,
            )
            self.session.add(base_promotion)
            await self.session.flush()
        else:
            base_promotion.campaign_id = campaign.id
            base_promotion.name = f"{campaign.name} offer"
            base_promotion.discount_type = config.discount_type
            base_promotion.discount_value = config.discount_value
            base_promotion.stackable = config.allow_loyalty_coupon
            base_promotion.priority = config.promotion_priority
            base_promotion.applicable_channel = channel
            base_promotion.starts_at = campaign.starts_at
            base_promotion.ends_at = campaign.ends_at
            base_promotion.is_active = active

        await self._sync_campaign_coupon(
            campaign=campaign,
            promotion=base_promotion,
            code=base_coupon_code,
            single_use=False,
            max_uses=None,
            per_customer_limit=None,
            active=active,
        )

        existing_loyalty = await self.session.scalar(
            select(Promotion).where(
                Promotion.retailer_id == campaign.retailer_id,
                Promotion.code == loyalty_promotion_code,
            )
        )
        coupon_enabled = (
            bool(config.coupon_code)
            and config.coupon_discount_type is not None
            and config.coupon_discount_value is not None
        )
        if not coupon_enabled:
            if existing_loyalty is not None:
                existing_loyalty.is_active = False
                coupons = list(
                    (
                        await self.session.scalars(
                            select(Coupon).where(Coupon.promotion_id == existing_loyalty.id)
                        )
                    ).all()
                )
                for coupon in coupons:
                    coupon.is_active = False
            await self.session.flush()
            return

        assert config.coupon_discount_type is not None
        assert config.coupon_discount_value is not None
        if existing_loyalty is None:
            existing_loyalty = Promotion(
                retailer_id=campaign.retailer_id,
                campaign_id=campaign.id,
                code=loyalty_promotion_code,
                name=f"{campaign.name} loyalty coupon",
                discount_type=config.coupon_discount_type,
                discount_value=config.coupon_discount_value,
                stackable=config.allow_loyalty_coupon,
                priority=config.promotion_priority + 1,
                applicable_channel=channel,
                starts_at=campaign.starts_at,
                ends_at=campaign.ends_at,
                is_active=active,
            )
            self.session.add(existing_loyalty)
            await self.session.flush()
        else:
            existing_loyalty.campaign_id = campaign.id
            existing_loyalty.name = f"{campaign.name} loyalty coupon"
            existing_loyalty.discount_type = config.coupon_discount_type
            existing_loyalty.discount_value = config.coupon_discount_value
            existing_loyalty.stackable = config.allow_loyalty_coupon
            existing_loyalty.priority = config.promotion_priority + 1
            existing_loyalty.applicable_channel = channel
            existing_loyalty.starts_at = campaign.starts_at
            existing_loyalty.ends_at = campaign.ends_at
            existing_loyalty.is_active = active

        await self._sync_campaign_coupon(
            campaign=campaign,
            promotion=existing_loyalty,
            code=config.coupon_code or "",
            single_use=config.coupon_per_customer_limit == 1,
            max_uses=config.coupon_max_uses,
            per_customer_limit=config.coupon_per_customer_limit,
            active=active,
        )
        await self.session.flush()

    async def _sync_campaign_coupon(
        self,
        *,
        campaign: Campaign,
        promotion: Promotion,
        code: str,
        single_use: bool,
        max_uses: int | None,
        per_customer_limit: int | None,
        active: bool,
    ) -> None:
        existing_codes = list(
            (
                await self.session.scalars(
                    select(Coupon).where(
                        Coupon.retailer_id == campaign.retailer_id,
                        Coupon.promotion_id == promotion.id,
                    )
                )
            ).all()
        )
        coupon = next((item for item in existing_codes if item.code == code), None)
        code_owner = await self.session.scalar(
            select(Coupon).where(
                Coupon.retailer_id == campaign.retailer_id,
                Coupon.code == code,
            )
        )
        if code_owner is not None and code_owner.promotion_id != promotion.id:
            raise ConflictError(
                message=f"Coupon code '{code}' is already assigned to another campaign.",
                code="COUPON_CODE_EXISTS",
            )
        for old_coupon in existing_codes:
            if old_coupon.code != code:
                old_coupon.is_active = False
        if coupon is None:
            coupon = Coupon(
                retailer_id=campaign.retailer_id,
                promotion_id=promotion.id,
                code=code,
                single_use=single_use,
                max_uses=max_uses,
                uses_count=0,
                per_customer_limit=per_customer_limit,
                expires_at=campaign.ends_at,
                is_active=active,
            )
            self.session.add(coupon)
        else:
            coupon.single_use = single_use
            coupon.max_uses = max_uses
            coupon.per_customer_limit = per_customer_limit
            coupon.expires_at = campaign.ends_at
            coupon.is_active = active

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
