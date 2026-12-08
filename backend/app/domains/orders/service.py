"""Order creation and retrieval service with transactional checkout and mode controls."""

import uuid
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.exceptions import ConflictError, ValidationAppError
from backend.app.database.base import utc_now
from backend.app.domains.carts.models import Cart
from backend.app.domains.inventory.service import InventoryService
from backend.app.domains.loyalty.models import LoyaltyAccount
from backend.app.domains.loyalty.service import INR_VALUE_PER_POINT, LoyaltyService
from backend.app.domains.orders.models import Order, OrderItem
from backend.app.domains.pricing.service import PricingService
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.service import (
    CouponConsumeSpec,
    PromotionService,
    ResolvedLinePricing,
)
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_order,
    resolve_product,
    resolve_retailer,
    resolve_shopper,
    resolve_store,
)
from backend.app.domains.simulation.models import Simulation
from backend.app.domains.simulation.modes import SimulationMode, quantize_money
from backend.app.schemas.retail import (
    CreateOrderRequest,
    OrderItemInput,
    OrderItemResponse,
    OrderResponse,
)

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class _PreparedLine:
    product: Product
    product_id: uuid.UUID
    sku: str
    quantity: int
    unit_cost_price: Decimal
    unit_list_price: Decimal
    unit_price: Decimal
    line_subtotal: Decimal
    line_cost: Decimal
    loyalty_eligible: bool


class OrderService:
    """Orchestrate omnichannel checkout across cart, pricing, promotions, inventory, loyalty."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.pricing_service = PricingService(session)
        self.inventory_service = InventoryService(session)
        self.promotion_service = PromotionService(session)
        self.loyalty_service = LoyaltyService(session)

    async def create_order(
        self,
        payload: CreateOrderRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> OrderResponse:
        """Checkout an explicit line list or a customer's persisted active cart into an Order."""
        retailer = await resolve_retailer(self.session, retailer_code)
        retailer_id = retailer.id
        currency = retailer.currency
        simulation_campaign_id: uuid.UUID | None = None
        if payload.simulation_id is not None:
            simulation = await self.session.scalar(
                select(Simulation).where(
                    Simulation.id == payload.simulation_id,
                    Simulation.retailer_id == retailer_id,
                )
            )
            if simulation is not None:
                simulation_campaign_id = simulation.campaign_id

        if payload.idempotency_key:
            existing_order = await self.session.scalar(
                select(Order)
                .options(selectinload(Order.items))
                .where(
                    Order.retailer_id == retailer_id,
                    Order.idempotency_key == payload.idempotency_key,
                )
            )
            if existing_order is not None:
                return self._to_schema(
                    existing_order,
                    mode=payload.mode,
                    net_margin_pct=self._compute_order_margin_pct(existing_order),
                )

        shopper = await resolve_shopper(self.session, retailer_id, payload.customer_id)
        store = await resolve_store(
            self.session,
            retailer_id,
            channel_type=payload.channel_type,
            store_code=payload.store_code,
        )
        shopper_id = shopper.id
        store_id = store.id

        active_cart: Cart | None = None
        cart_id: uuid.UUID | None = None
        line_inputs: list[OrderItemInput]
        effective_coupon_codes = list(payload.coupon_codes)
        effective_promo_codes = list(payload.promotion_codes)

        if payload.items is not None:
            line_inputs = list(payload.items)
        else:
            active_cart = await self.session.scalar(
                select(Cart)
                .options(selectinload(Cart.items))
                .where(
                    Cart.retailer_id == retailer_id,
                    Cart.shopper_id == shopper_id,
                    Cart.status == "active",
                )
                .order_by(Cart.updated_at.desc())
            )
            if active_cart is None or not active_cart.items:
                raise ValidationAppError(
                    message="No checkout items supplied and customer's active cart is empty.",
                    code="EMPTY_CHECKOUT",
                )
            cart_id = active_cart.id
            line_inputs = [
                OrderItemInput(product_id=str(ci.product_id), quantity=ci.quantity)
                for ci in sorted(active_cart.items, key=lambda c: c.sku)
            ]
            if not effective_coupon_codes and active_cart.applied_coupon_codes:
                effective_coupon_codes = list(active_cart.applied_coupon_codes)
            if not effective_promo_codes and active_cart.applied_promotion_codes:
                effective_promo_codes = list(active_cart.applied_promotion_codes)

        if not line_inputs:
            raise ValidationAppError(
                message="Order must contain at least one line item.",
                code="EMPTY_CHECKOUT",
            )

        # Merge duplicate SKUs in request if caller passed the same product multiple times
        merged_inputs = await self._merge_and_prepare_lines(retailer_id, line_inputs)

        # Check loyalty redemption availability upfront before deducting stock
        redeem_points = payload.loyalty_points_to_redeem
        requested_loyalty_discount = Decimal("0.00")
        if redeem_points > 0:
            account = await self.session.scalar(
                select(LoyaltyAccount).where(
                    LoyaltyAccount.retailer_id == retailer_id,
                    LoyaltyAccount.shopper_id == shopper_id,
                )
            )
            if account is None or account.points_balance < redeem_points:
                avail_pts = account.points_balance if account is not None else 0
                raise ConflictError(
                    message=(
                        f"Insufficient loyalty points: requested {redeem_points}, "
                        f"available {avail_pts}."
                    ),
                    code="INSUFFICIENT_LOYALTY_POINTS",
                )
            requested_loyalty_discount = quantize_money(
                Decimal(redeem_points) * INR_VALUE_PER_POINT
            )

        resolved_for_promo = [
            ResolvedLinePricing(
                product=pl.product,
                quantity=pl.quantity,
                unit_price=pl.unit_price,
                line_subtotal=pl.line_subtotal,
                line_cost=pl.line_cost,
            )
            for pl in merged_inputs
        ]
        promo_eval, used_coupons = await self.promotion_service.evaluate_discounts(
            retailer_id=retailer_id,
            currency=currency,
            channel_type=payload.channel_type,
            resolved_lines=resolved_for_promo,
            coupon_codes=effective_coupon_codes,
            promotion_codes=effective_promo_codes,
            mode=payload.mode,
            campaign_id=simulation_campaign_id,
            extra_fixed_discount=requested_loyalty_discount,
        )

        # Snapshot primitives before VULNERABLE TOCTOU deduction releases the read lock
        coupon_specs = [
            CouponConsumeSpec(id=c.id, code=c.code, max_uses=c.max_uses) for c in used_coupons
        ]
        applied_promo_codes = [p.promotion_code for p in promo_eval.applied_promotions]
        applied_coupon_codes = list(promo_eval.applied_coupon_codes)
        subtotal_amount = promo_eval.subtotal_amount
        promo_discount_amount = promo_eval.discount_amount
        actual_loyalty_discount = min(
            requested_loyalty_discount,
            quantize_money(max(Decimal("0.00"), subtotal_amount - promo_discount_amount)),
        )
        net_total_amount = promo_eval.net_total_amount
        net_margin_pct = promo_eval.net_margin_pct

        # Step 1 of write phase: deduct inventory per line according to simulation mode
        oversell_detected = False
        for idx, line in enumerate(merged_inputs):
            deduct_product = (
                await resolve_product(self.session, retailer_id, line.product_id)
                if idx > 0 and payload.mode == SimulationMode.VULNERABLE
                else line.product
            )
            deduction = await self.inventory_service.reserve_for_checkout(
                retailer_id=retailer_id,
                product=deduct_product,
                quantity=line.quantity,
                channel_type=payload.channel_type,
                mode=payload.mode,
                race_delay_ms=payload.race_delay_ms,
            )
            oversell_detected = oversell_detected or deduction.oversell_detected

        # Reload shopper cleanly in case VULNERABLE mode reset the read snapshot
        shopper = await resolve_shopper(self.session, retailer_id, shopper_id)

        # Consume coupon redemptions using rollback-safe scalar specs
        await self.promotion_service.consume_coupons(coupon_specs, mode=payload.mode)

        # Allocate discounts across order items deterministically down to 0.01 INR
        allocated_lines = self._allocate_line_totals(merged_inputs, net_total_amount)
        order_number = f"ORD-{uuid.uuid4().hex[:10].upper()}"

        order = Order(
            retailer_id=retailer_id,
            store_id=store_id,
            simulation_id=payload.simulation_id,
            shopper_id=shopper_id,
            order_number=order_number,
            channel_type=payload.channel_type,
            currency=currency,
            subtotal_amount=subtotal_amount,
            discount_amount=promo_discount_amount,
            loyalty_discount_amount=actual_loyalty_discount,
            total_amount=net_total_amount,
            refunded_amount=Decimal("0.00"),
            applied_promotion_codes=applied_promo_codes,
            applied_coupon_codes=applied_coupon_codes,
            status="completed",
            idempotency_key=payload.idempotency_key,
        )
        self.session.add(order)
        await self.session.flush()

        for line, line_total, unit_paid in allocated_lines:
            self.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=line.product_id,
                    sku=line.sku,
                    quantity=line.quantity,
                    returned_quantity=0,
                    unit_cost_price=line.unit_cost_price,
                    unit_list_price=line.unit_list_price,
                    unit_paid_price=unit_paid,
                    line_total=line_total,
                )
            )
        await self.session.flush()

        if redeem_points > 0:
            await self.loyalty_service.redeem_points(
                retailer_id=retailer_id,
                shopper=shopper,
                points=redeem_points,
                simulation_id=payload.simulation_id,
                order_id=order.id,
                reason=f"Redeemed on order {order.order_number}",
            )

        eligible_net = sum(
            (lt for ln, lt, _ in allocated_lines if ln.loyalty_eligible),
            Decimal("0.00"),
        )
        points_earned = await self.loyalty_service.award_points_for_order(
            order=order,
            eligible_net_amount=quantize_money(eligible_net),
            shopper_id=shopper_id,
        )

        if cart_id is not None:
            cart_row = await self.session.scalar(select(Cart).where(Cart.id == cart_id))
            if cart_row is not None:
                cart_row.status = "converted"
                cart_row.updated_at = utc_now()

        await self.session.commit()

        loaded_order = await self.session.scalar(
            select(Order).options(selectinload(Order.items)).where(Order.id == order.id)
        )
        assert loaded_order is not None

        logger.info(
            "order.created",
            order_number=loaded_order.order_number,
            mode=payload.mode.value,
            channel_type=payload.channel_type,
            total_amount=str(loaded_order.total_amount),
            oversell_detected=oversell_detected,
        )
        return self._to_schema(
            loaded_order,
            mode=payload.mode,
            net_margin_pct=net_margin_pct,
            loyalty_points_earned=points_earned,
            loyalty_points_redeemed=redeem_points,
            oversell_detected=oversell_detected,
        )

    async def get_order(
        self,
        order_ref: str | uuid.UUID,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> OrderResponse:
        """Retrieve a persisted order and its line items by UUID or order_number."""
        retailer = await resolve_retailer(self.session, retailer_code)
        order = await resolve_order(self.session, retailer.id, order_ref)
        loaded = await self.session.scalar(
            select(Order).options(selectinload(Order.items)).where(Order.id == order.id)
        )
        assert loaded is not None
        return self._to_schema(
            loaded,
            mode=SimulationMode.FIXED,
            net_margin_pct=self._compute_order_margin_pct(loaded),
        )

    async def _merge_and_prepare_lines(
        self,
        retailer_id: uuid.UUID,
        line_inputs: list[OrderItemInput],
    ) -> list[_PreparedLine]:
        qty_by_product: dict[uuid.UUID, tuple[Product, int, Decimal]] = {}
        for item in line_inputs:
            product = await resolve_product(self.session, retailer_id, item.product_id)
            validated_price = self.pricing_service.validate_unit_price(
                product, proposed_unit_price=item.proposed_unit_price
            )
            if product.id in qty_by_product:
                prev_prod, prev_qty, prev_price = qty_by_product[product.id]
                qty_by_product[product.id] = (prev_prod, prev_qty + item.quantity, prev_price)
            else:
                qty_by_product[product.id] = (product, item.quantity, validated_price)

        prepared: list[_PreparedLine] = []
        for product, qty, unit_price in qty_by_product.values():
            prepared.append(
                _PreparedLine(
                    product=product,
                    product_id=product.id,
                    sku=product.sku,
                    quantity=qty,
                    unit_cost_price=product.cost_price,
                    unit_list_price=product.normal_selling_price,
                    unit_price=unit_price,
                    line_subtotal=quantize_money(unit_price * qty),
                    line_cost=quantize_money(product.cost_price * qty),
                    loyalty_eligible=product.loyalty_eligible,
                )
            )
        prepared.sort(key=lambda pl: pl.sku)
        return prepared

    def _allocate_line_totals(
        self,
        lines: list[_PreparedLine],
        net_total: Decimal,
    ) -> list[tuple[_PreparedLine, Decimal, Decimal]]:
        subtotal = sum((line.line_subtotal for line in lines), Decimal("0.00"))
        if subtotal <= Decimal("0.00") or net_total <= Decimal("0.00"):
            return [(line, Decimal("0.00"), Decimal("0.00")) for line in lines]

        allocated: list[tuple[_PreparedLine, Decimal, Decimal]] = []
        running = Decimal("0.00")
        for idx, line in enumerate(lines):
            if idx == len(lines) - 1:
                line_total = quantize_money(max(Decimal("0.00"), net_total - running))
            else:
                ratio = line.line_subtotal / subtotal
                line_total = quantize_money(net_total * ratio)
                running = quantize_money(running + line_total)
            unit_paid = (line_total / Decimal(line.quantity)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            allocated.append((line, line_total, unit_paid))
        return allocated

    def _compute_order_margin_pct(self, order: Order) -> Decimal:
        total_cost = sum(
            (quantize_money(it.unit_cost_price * it.quantity) for it in order.items),
            Decimal("0.00"),
        )
        if order.total_amount <= Decimal("0.00"):
            return Decimal("-100.00") if total_cost > Decimal("0.00") else Decimal("0.00")
        margin = order.total_amount - total_cost
        return quantize_money((margin / order.total_amount) * Decimal("100.00"))

    def _to_schema(
        self,
        order: Order,
        *,
        mode: SimulationMode,
        net_margin_pct: Decimal,
        loyalty_points_earned: int = 0,
        loyalty_points_redeemed: int = 0,
        oversell_detected: bool = False,
    ) -> OrderResponse:
        ordered_items = sorted(order.items, key=lambda it: it.sku)
        return OrderResponse(
            id=order.id,
            order_number=order.order_number,
            customer_id=order.shopper_id or uuid.UUID(int=0),
            store_id=order.store_id,
            channel_type=order.channel_type,
            currency=order.currency,
            subtotal_amount=order.subtotal_amount,
            discount_amount=order.discount_amount,
            loyalty_discount_amount=order.loyalty_discount_amount,
            total_amount=order.total_amount,
            refunded_amount=order.refunded_amount,
            applied_promotion_codes=list(order.applied_promotion_codes),
            applied_coupon_codes=list(order.applied_coupon_codes),
            status=order.status,
            idempotency_key=order.idempotency_key,
            mode=mode,
            net_margin_pct=net_margin_pct,
            loyalty_points_earned=loyalty_points_earned,
            loyalty_points_redeemed=loyalty_points_redeemed,
            oversell_detected=oversell_detected,
            items=[OrderItemResponse.model_validate(it) for it in ordered_items],
            created_at=order.created_at,
        )
