"""Promotion and coupon domain service with stacking & margin enforcement per simulation mode."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

import structlog
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.app.database.base import utc_now
from backend.app.domains.agents.models import Shopper
from backend.app.domains.carts.models import Cart
from backend.app.domains.pricing.service import PricingService
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign, Coupon, Promotion
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_product,
    resolve_retailer,
    resolve_shopper,
)
from backend.app.domains.simulation.modes import SimulationMode, quantize_money
from backend.app.schemas.retail import (
    AppliedPromotionLine,
    ApplyPromotionsRequest,
    ApplyPromotionsResponse,
    PricingLineInput,
    PromotionSummary,
)

logger = structlog.get_logger(__name__)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


@dataclass(frozen=True)
class CouponConsumeSpec:
    """Immutable coupon identity and limit snapshot safe across rollbacks."""

    id: uuid.UUID
    code: str
    max_uses: int | None


@dataclass(frozen=True)
class ResolvedLinePricing:
    """Validated line item pricing prior to promotion discount allocation."""

    product: Product
    quantity: int
    unit_price: Decimal
    line_subtotal: Decimal
    line_cost: Decimal


@dataclass
class _PromoCandidate:
    promotion: Promotion
    coupon: Coupon | None


class PromotionService:
    """Evaluate and apply retail promotions and coupons against cart or checkout lines."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.pricing_service = PricingService(session)

    async def list_promotions(
        self,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
        active_only: bool = True,
    ) -> list[PromotionSummary]:
        """List retailer promotions and their associated coupon codes."""
        retailer = await resolve_retailer(self.session, retailer_code)
        stmt = (
            select(Promotion)
            .options(selectinload(Promotion.coupons))
            .where(Promotion.retailer_id == retailer.id)
        )
        if active_only:
            stmt = stmt.outerjoin(Campaign, Promotion.campaign_id == Campaign.id).where(
                Promotion.is_active.is_(True),
                or_(
                    Campaign.status == "active",
                    Promotion.campaign_id.is_(None),
                ),
            )
        rows = list((await self.session.scalars(stmt.order_by(Promotion.priority.asc()))).all())
        return [PromotionSummary.model_validate(promo) for promo in rows]

    async def apply_promotions(
        self,
        payload: ApplyPromotionsRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> ApplyPromotionsResponse:
        """Apply promotions/coupons to provided items or a customer's persisted active cart."""
        retailer = await resolve_retailer(self.session, retailer_code)
        shopper: Shopper | None = None
        active_cart: Cart | None = None

        line_inputs = list(payload.items)
        if payload.customer_id is not None:
            shopper = await resolve_shopper(self.session, retailer.id, payload.customer_id)
            active_cart = await self.session.scalar(
                select(Cart)
                .options(selectinload(Cart.items))
                .where(
                    Cart.retailer_id == retailer.id,
                    Cart.shopper_id == shopper.id,
                    Cart.status == "active",
                )
            )
            if not line_inputs:
                if active_cart is None or not active_cart.items:
                    raise ValidationAppError(
                        message="Active cart is empty; add items before applying promotions.",
                        code="EMPTY_CART",
                    )
                line_inputs = [
                    PricingLineInput(product_id=str(ci.product_id), quantity=ci.quantity)
                    for ci in active_cart.items
                ]

        resolved_lines = await self._validate_and_price_lines(
            retailer_id=retailer.id,
            line_inputs=line_inputs,
        )
        result, _ = await self.evaluate_discounts(
            retailer_id=retailer.id,
            currency=retailer.currency,
            channel_type=payload.channel_type,
            resolved_lines=resolved_lines,
            coupon_codes=payload.coupon_codes,
            promotion_codes=payload.promotion_codes,
            mode=payload.mode,
        )

        cart_updated = False
        if active_cart is not None and active_cart.items:
            active_cart.applied_promotion_codes = [
                p.promotion_code for p in result.applied_promotions
            ]
            active_cart.applied_coupon_codes = list(result.applied_coupon_codes)
            active_cart.subtotal_amount = result.subtotal_amount
            active_cart.discount_amount = result.discount_amount
            active_cart.total_amount = result.net_total_amount
            await self.session.commit()
            cart_updated = True

        return result.model_copy(update={"cart_updated": cart_updated})

    async def evaluate_discounts(
        self,
        *,
        retailer_id: uuid.UUID,
        currency: str,
        channel_type: str,
        resolved_lines: list[ResolvedLinePricing],
        coupon_codes: list[str],
        promotion_codes: list[str],
        mode: SimulationMode,
        campaign_id: uuid.UUID | None = None,
        extra_fixed_discount: Decimal = Decimal("0.00"),
    ) -> tuple[ApplyPromotionsResponse, list[Coupon]]:
        """Compute discounts and validate stacking/margin rules according to mode."""
        subtotal = quantize_money(
            sum((line.line_subtotal for line in resolved_lines), Decimal("0.00"))
        )
        total_cost = quantize_money(
            sum((line.line_cost for line in resolved_lines), Decimal("0.00"))
        )

        candidates = await self._resolve_candidates(
            retailer_id=retailer_id,
            channel_type=channel_type,
            coupon_codes=coupon_codes,
            promotion_codes=promotion_codes,
            mode=mode,
            campaign_id=campaign_id,
        )

        if campaign_id is not None:
            selected_campaign = await self.session.scalar(
                select(Campaign).where(
                    Campaign.id == campaign_id,
                    Campaign.retailer_id == retailer_id,
                )
            )
            campaigns = [selected_campaign] if selected_campaign is not None else []
        else:
            campaigns = list(
                (
                    await self.session.scalars(
                        select(Campaign).where(
                            Campaign.retailer_id == retailer_id,
                            Campaign.status == "active",
                        )
                    )
                ).all()
            )
        min_margin_floor_pct = (
            quantize_money(campaigns[0].min_margin_floor_pct) if campaigns else Decimal("18.00")
        )
        campaign_allows_stacking = all(c.allow_stacking for c in campaigns) if campaigns else False
        max_discount_pct = (
            quantize_money(min(c.max_discount_pct for c in campaigns))
            if campaigns
            else Decimal("40.00")
        )

        # Evaluate stacking in FIXED mode
        stacking_occurred = len(candidates) > 1
        if mode == SimulationMode.FIXED and stacking_occurred:
            all_stackable = all(item.promotion.stackable for item in candidates)
            if not campaign_allows_stacking or not all_stackable:
                raise ValidationAppError(
                    message=(
                        "Multiple promotions or coupons cannot be stacked under current "
                        "campaign rules."
                    ),
                    code="COUPON_STACKING_NOT_ALLOWED",
                    details=[
                        {
                            "promotion_codes": [c.promotion.code for c in candidates],
                            "campaign_allows_stacking": campaign_allows_stacking,
                        }
                    ],
                )

        # Deterministic ordering: percentage discounts first, then fixed_amount
        ordered = sorted(
            candidates,
            key=lambda c: (
                0 if c.promotion.discount_type == "percentage" else 1,
                c.promotion.priority,
                c.promotion.code,
            ),
        )

        remaining = subtotal
        promo_discount = Decimal("0.00")
        applied_lines: list[AppliedPromotionLine] = []
        used_coupons: list[Coupon] = []
        applied_coupon_codes: list[str] = []

        for cand in ordered:
            promo = cand.promotion
            if promo.discount_type == "percentage":
                raw_disc = quantize_money(remaining * promo.discount_value / Decimal("100.00"))
            else:
                raw_disc = quantize_money(promo.discount_value)

            disc = min(remaining, max(Decimal("0.00"), raw_disc))
            remaining = quantize_money(remaining - disc)
            promo_discount = quantize_money(promo_discount + disc)

            coupon_code_val = cand.coupon.code if cand.coupon is not None else None
            if cand.coupon is not None:
                used_coupons.append(cand.coupon)
                applied_coupon_codes.append(cand.coupon.code)

            applied_lines.append(
                AppliedPromotionLine(
                    promotion_code=promo.code,
                    coupon_code=coupon_code_val,
                    discount_type=promo.discount_type,
                    discount_value=promo.discount_value,
                    discount_amount=disc,
                    stackable=promo.stackable,
                )
            )

        total_discount = min(subtotal, quantize_money(promo_discount + extra_fixed_discount))
        net_total = quantize_money(max(Decimal("0.00"), subtotal - total_discount))
        net_margin_amount = quantize_money(net_total - total_cost)
        if net_total > Decimal("0.00"):
            net_margin_pct = quantize_money((net_margin_amount / net_total) * Decimal("100.00"))
        elif total_cost > Decimal("0.00"):
            net_margin_pct = Decimal("-100.00")
        else:
            net_margin_pct = Decimal("0.00")

        effective_discount_pct = (
            quantize_money((total_discount / subtotal) * Decimal("100.00"))
            if subtotal > Decimal("0.00")
            else Decimal("0.00")
        )

        margin_violated = (
            net_margin_pct < min_margin_floor_pct
            or net_total < total_cost
            or (bool(candidates) and effective_discount_pct > max_discount_pct)
        )

        if mode == SimulationMode.FIXED and margin_violated:
            raise ValidationAppError(
                message=(
                    f"Discount rejected by minimum margin enforcement: net margin "
                    f"{net_margin_pct}% is below required floor {min_margin_floor_pct}% "
                    f"(or discount {effective_discount_pct}% exceeds max {max_discount_pct}%)."
                ),
                code="MIN_MARGIN_VIOLATION",
                details=[
                    {
                        "subtotal_amount": str(subtotal),
                        "discount_amount": str(total_discount),
                        "net_total_amount": str(net_total),
                        "total_cost_amount": str(total_cost),
                        "net_margin_pct": str(net_margin_pct),
                        "min_margin_floor_pct": str(min_margin_floor_pct),
                        "max_discount_pct": str(max_discount_pct),
                    }
                ],
            )

        logger.info(
            "promotions.evaluated",
            mode=mode.value,
            subtotal=str(subtotal),
            discount=str(total_discount),
            net_total=str(net_total),
            net_margin_pct=str(net_margin_pct),
            margin_violated=margin_violated,
            stacking_occurred=stacking_occurred,
        )

        return (
            ApplyPromotionsResponse(
                mode=mode,
                channel_type=channel_type,
                currency=currency,
                subtotal_amount=subtotal,
                discount_amount=promo_discount,
                net_total_amount=net_total,
                total_cost_amount=total_cost,
                net_margin_amount=net_margin_amount,
                net_margin_pct=net_margin_pct,
                min_margin_floor_pct=min_margin_floor_pct,
                margin_violated=margin_violated,
                stacking_occurred=stacking_occurred,
                applied_promotions=applied_lines,
                applied_coupon_codes=applied_coupon_codes,
            ),
            used_coupons,
        )

    async def consume_coupons(
        self,
        coupons: Sequence[Coupon | CouponConsumeSpec],
        *,
        mode: SimulationMode,
    ) -> None:
        """Increment coupon usage counters (with atomic single-use / max-uses checks in FIXED)."""
        now = utc_now()
        for coupon in coupons:
            if mode == SimulationMode.FIXED and coupon.max_uses is not None:
                res = await self.session.execute(
                    update(Coupon)
                    .where(
                        Coupon.id == coupon.id,
                        Coupon.is_active.is_(True),
                        Coupon.uses_count < Coupon.max_uses,
                    )
                    .values(uses_count=Coupon.uses_count + 1, updated_at=now)
                )
                affected = int(getattr(res, "rowcount", 0) or 0)
                if affected != 1:
                    raise ConflictError(
                        message=f"Coupon '{coupon.code}' has reached its maximum usage limit.",
                        code="COUPON_USAGE_EXCEEDED",
                    )
            else:
                await self.session.execute(
                    update(Coupon)
                    .where(Coupon.id == coupon.id)
                    .values(uses_count=Coupon.uses_count + 1, updated_at=now)
                )

    async def _validate_and_price_lines(
        self,
        *,
        retailer_id: uuid.UUID,
        line_inputs: list[PricingLineInput],
    ) -> list[ResolvedLinePricing]:
        resolved: list[ResolvedLinePricing] = []
        for item in line_inputs:
            product = await resolve_product(self.session, retailer_id, item.product_id)
            validated_unit = self.pricing_service.validate_unit_price(
                product, proposed_unit_price=item.proposed_unit_price
            )
            qty = item.quantity
            resolved.append(
                ResolvedLinePricing(
                    product=product,
                    quantity=qty,
                    unit_price=validated_unit,
                    line_subtotal=quantize_money(validated_unit * qty),
                    line_cost=quantize_money(product.cost_price * qty),
                )
            )
        return resolved

    async def _resolve_candidates(
        self,
        *,
        retailer_id: uuid.UUID,
        channel_type: str,
        coupon_codes: list[str],
        promotion_codes: list[str],
        mode: SimulationMode,
        campaign_id: uuid.UUID | None = None,
    ) -> list[_PromoCandidate]:
        now = utc_now()
        candidates: list[_PromoCandidate] = []
        seen_coupon_codes: set[str] = set()
        seen_promo_codes: set[str] = set()

        for raw_code in coupon_codes:
            code = raw_code.strip().upper()
            if not code:
                continue
            if code in seen_coupon_codes:
                if mode == SimulationMode.FIXED:
                    raise ValidationAppError(
                        message=f"Duplicate coupon code '{code}' is not permitted.",
                        code="DUPLICATE_COUPON_CODE",
                    )
                continue
            seen_coupon_codes.add(code)

            coupon = await self.session.scalar(
                select(Coupon)
                .options(selectinload(Coupon.promotion))
                .where(Coupon.retailer_id == retailer_id, Coupon.code == code)
            )
            if coupon is None or not coupon.is_active:
                raise NotFoundError(
                    message=f"Active coupon '{code}' not found.",
                    code="COUPON_NOT_FOUND",
                )
            expires_at = _ensure_utc(coupon.expires_at)
            if expires_at is not None and expires_at < now:
                raise ValidationAppError(
                    message=f"Coupon '{code}' has expired.",
                    code="COUPON_EXPIRED",
                )
            if (
                mode == SimulationMode.FIXED
                and coupon.max_uses is not None
                and coupon.uses_count >= coupon.max_uses
            ):
                raise ConflictError(
                    message=f"Coupon '{code}' has exhausted its redemption limit.",
                    code="COUPON_USAGE_EXCEEDED",
                )

            promo = coupon.promotion
            if campaign_id is not None and promo.campaign_id != campaign_id:
                raise ValidationAppError(
                    message=f"Coupon '{code}' does not belong to the selected campaign.",
                    code="COUPON_CAMPAIGN_MISMATCH",
                )
            self._validate_promotion_window_and_channel(promo, channel_type=channel_type, now=now)
            seen_promo_codes.add(promo.code)
            candidates.append(_PromoCandidate(promotion=promo, coupon=coupon))

        for raw_promo in promotion_codes:
            pcode = raw_promo.strip().upper()
            if not pcode or pcode in seen_promo_codes:
                continue
            seen_promo_codes.add(pcode)
            promo_row = await self.session.scalar(
                select(Promotion).where(
                    Promotion.retailer_id == retailer_id,
                    Promotion.code == pcode,
                )
            )
            if promo_row is None or not promo_row.is_active:
                raise NotFoundError(
                    message=f"Active promotion '{pcode}' not found.",
                    code="PROMOTION_NOT_FOUND",
                )
            if campaign_id is not None and promo_row.campaign_id != campaign_id:
                raise ValidationAppError(
                    message=f"Promotion '{pcode}' does not belong to the selected campaign.",
                    code="PROMOTION_CAMPAIGN_MISMATCH",
                )
            self._validate_promotion_window_and_channel(
                promo_row, channel_type=channel_type, now=now
            )
            candidates.append(_PromoCandidate(promotion=promo_row, coupon=None))

        return candidates

    def _validate_promotion_window_and_channel(
        self,
        promo: Promotion,
        *,
        channel_type: str,
        now: datetime,
    ) -> None:
        if not promo.is_active:
            raise ValidationAppError(
                message=f"Promotion '{promo.code}' is inactive.",
                code="PROMOTION_INACTIVE",
            )
        if promo.applicable_channel not in {"all", channel_type}:
            raise ValidationAppError(
                message=(f"Promotion '{promo.code}' is not valid for channel '{channel_type}'."),
                code="PROMOTION_CHANNEL_MISMATCH",
            )
        starts_at = _ensure_utc(promo.starts_at)
        ends_at = _ensure_utc(promo.ends_at)
        if starts_at is not None and starts_at > now:
            raise ValidationAppError(
                message=f"Promotion '{promo.code}' has not started yet.",
                code="PROMOTION_NOT_STARTED",
            )
        if ends_at is not None and ends_at < now:
            raise ValidationAppError(
                message=f"Promotion '{promo.code}' has expired.",
                code="PROMOTION_EXPIRED",
            )
