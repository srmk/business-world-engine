"""Pricing domain service enforcing unit price validation across all simulation modes."""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import ValidationAppError
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_product,
    resolve_retailer,
)
from backend.app.domains.simulation.modes import SimulationMode, quantize_money
from backend.app.schemas.retail import PriceValidationResult, ProductPricingResponse

DEFAULT_MIN_MARGIN_FLOOR_PCT = Decimal("18.00")


class PricingService:
    """Deterministic pricing, margin calculation, and strict price-bound validation."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_pricing(
        self,
        product_ref: str | uuid.UUID,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
        proposed_unit_price: Decimal | None = None,
        mode: SimulationMode = SimulationMode.FIXED,
    ) -> ProductPricingResponse:
        """Fetch product pricing breakdown and validate effective/proposed unit price."""
        retailer = await resolve_retailer(self.session, retailer_code)
        product = await resolve_product(self.session, retailer.id, product_ref)
        min_margin_floor = await self.get_active_min_margin_floor(retailer.id)
        validation = self.evaluate_unit_price(product, proposed_unit_price=proposed_unit_price)

        return ProductPricingResponse(
            product_id=product.id,
            sku=product.sku,
            product_name=product.name,
            currency=retailer.currency,
            cost_price=product.cost_price,
            normal_selling_price=product.normal_selling_price,
            minimum_permitted_price=product.minimum_permitted_price,
            maximum_permitted_price=product.maximum_permitted_price,
            current_selling_price=product.current_selling_price,
            campaign_min_margin_floor_pct=min_margin_floor,
            loyalty_eligible=product.loyalty_eligible,
            mode=mode,
            price_validation=validation,
        )

    async def get_active_min_margin_floor(self, retailer_id: uuid.UUID) -> Decimal:
        """Return active campaign minimum margin floor percentage, or default 18.00%."""
        campaign = await self.session.scalar(
            select(Campaign)
            .where(Campaign.retailer_id == retailer_id, Campaign.status == "active")
            .order_by(Campaign.created_at.desc())
        )
        if campaign is not None:
            return quantize_money(campaign.min_margin_floor_pct)
        return DEFAULT_MIN_MARGIN_FLOOR_PCT

    def evaluate_unit_price(
        self,
        product: Product,
        *,
        proposed_unit_price: Decimal | None = None,
    ) -> PriceValidationResult:
        """Evaluate whether catalog and proposed unit prices respect permitted catalog bounds."""
        candidate = (
            quantize_money(proposed_unit_price)
            if proposed_unit_price is not None
            else quantize_money(product.current_selling_price)
        )
        min_p = quantize_money(product.minimum_permitted_price)
        max_p = quantize_money(product.maximum_permitted_price)
        cost_p = quantize_money(product.cost_price)
        catalog_p = quantize_money(product.current_selling_price)

        unit_margin_amount = quantize_money(candidate - cost_p)
        unit_margin_pct = (
            quantize_money((unit_margin_amount / candidate) * Decimal("100"))
            if candidate > Decimal("0.00")
            else Decimal("0.00")
        )

        reason = "Unit price within permitted catalog bounds."
        is_valid = True
        if candidate < Decimal("0.00"):
            is_valid = False
            reason = f"Unit price {candidate} must not be negative."
        elif candidate < min_p or candidate > max_p:
            is_valid = False
            reason = (
                f"Unit price {candidate} for SKU '{product.sku}' is outside permitted bounds "
                f"[{min_p}, {max_p}]."
            )
        elif proposed_unit_price is not None and candidate != catalog_p:
            is_valid = False
            reason = (
                f"Proposed unit price {candidate} does not match authoritative "
                f"catalog price {catalog_p} for SKU '{product.sku}'."
            )

        return PriceValidationResult(
            is_valid=is_valid,
            validated_unit_price=candidate,
            minimum_permitted_price=min_p,
            maximum_permitted_price=max_p,
            unit_margin_amount=unit_margin_amount,
            unit_margin_pct=unit_margin_pct,
            reason=reason,
        )

    def validate_unit_price(
        self,
        product: Product,
        *,
        proposed_unit_price: Decimal | None = None,
    ) -> Decimal:
        """Enforce unit price validation strictly in BOTH VULNERABLE and FIXED modes."""
        if not product.is_active:
            raise ValidationAppError(
                message=f"Product '{product.sku}' is inactive.",
                code="PRODUCT_INACTIVE",
            )
        result = self.evaluate_unit_price(product, proposed_unit_price=proposed_unit_price)
        if not result.is_valid:
            raise ValidationAppError(
                message=result.reason,
                code="PRICE_VALIDATION_FAILED",
                details=[
                    {
                        "sku": product.sku,
                        "candidate_price": str(result.validated_unit_price),
                        "minimum_permitted_price": str(result.minimum_permitted_price),
                        "maximum_permitted_price": str(result.maximum_permitted_price),
                    }
                ],
            )
        return result.validated_unit_price
