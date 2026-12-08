"""Persistent shopping cart domain service backed by SQLite."""

import uuid
from decimal import Decimal

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.database.base import utc_now
from backend.app.domains.agents.models import Shopper
from backend.app.domains.carts.models import Cart, CartItem
from backend.app.domains.inventory.service import InventoryService
from backend.app.domains.pricing.service import PricingService
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_product,
    resolve_retailer,
    resolve_shopper,
    resolve_store,
)
from backend.app.domains.retailers.models import Store
from backend.app.domains.simulation.modes import quantize_money
from backend.app.schemas.retail import (
    CartItemInput,
    CartItemResponse,
    CartResponse,
    CartUpsertRequest,
)

logger = structlog.get_logger(__name__)


class CartService:
    """Create, update, and retrieve persisted omnichannel customer carts in SQLite."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.pricing_service = PricingService(session)
        self.inventory_service = InventoryService(session)

    async def upsert_cart(
        self,
        payload: CartUpsertRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> CartResponse:
        """Add or update items in a customer's active cart with strict price validation."""
        retailer = await resolve_retailer(self.session, retailer_code)
        shopper = await resolve_shopper(self.session, retailer.id, payload.customer_id)
        store = await resolve_store(self.session, retailer.id, channel_type=payload.channel_type)

        cart = await self._load_active_cart(retailer.id, shopper.id)
        if cart is None:
            cart = Cart(
                retailer_id=retailer.id,
                shopper_id=shopper.id,
                store_id=store.id,
                channel_type=payload.channel_type,
                currency=retailer.currency,
                status="active",
                applied_promotion_codes=[],
                applied_coupon_codes=[],
                subtotal_amount=Decimal("0.00"),
                discount_amount=Decimal("0.00"),
                total_amount=Decimal("0.00"),
                items=[],
            )
            self.session.add(cart)
            await self.session.flush()
            existing_items: list[CartItem] = []
        else:
            cart.store_id = store.id
            cart.channel_type = payload.channel_type
            existing_items = list(
                (
                    await self.session.scalars(
                        select(CartItem).where(CartItem.cart_id == cart.id)
                    )
                ).all()
            )

        requested_items = list(payload.items)
        if payload.product_id is not None:
            requested_items.append(
                CartItemInput(
                    product_id=payload.product_id,
                    quantity=payload.quantity,
                    proposed_unit_price=payload.proposed_unit_price,
                )
            )

        existing_by_product: dict[uuid.UUID, CartItem] = {
            item.product_id: item for item in existing_items
        }
        if payload.replace:
            for item in existing_items:
                await self.session.delete(item)
            await self.session.flush()
            existing_by_product.clear()

        for item_in in requested_items:
            product = await resolve_product(self.session, retailer.id, item_in.product_id)
            validated_price = self.pricing_service.validate_unit_price(
                product, proposed_unit_price=item_in.proposed_unit_price
            )

            existing = existing_by_product.get(product.id)
            if item_in.quantity == 0:
                if existing is not None:
                    await self.session.delete(existing)
                    existing_by_product.pop(product.id, None)
                continue

            await self.inventory_service.ensure_channel_stock(
                retailer_id=retailer.id,
                product_id=product.id,
                quantity=item_in.quantity,
                channel_type=payload.channel_type,
            )

            line_total = quantize_money(validated_price * item_in.quantity)
            if existing is not None:
                existing.quantity = item_in.quantity
                existing.unit_list_price = product.normal_selling_price
                existing.unit_selling_price = validated_price
                existing.line_total = line_total
                existing.updated_at = utc_now()
            else:
                new_item = CartItem(
                    cart_id=cart.id,
                    product_id=product.id,
                    sku=product.sku,
                    quantity=item_in.quantity,
                    unit_list_price=product.normal_selling_price,
                    unit_selling_price=validated_price,
                    line_total=line_total,
                )
                self.session.add(new_item)
                existing_by_product[product.id] = new_item

        await self.session.flush()
        subtotal = quantize_money(
            sum((ci.line_total for ci in existing_by_product.values()), Decimal("0.00"))
        )
        discount = min(subtotal, quantize_money(cart.discount_amount))
        cart.subtotal_amount = subtotal
        cart.discount_amount = discount
        cart.total_amount = quantize_money(max(Decimal("0.00"), subtotal - discount))
        cart.updated_at = utc_now()

        await self.session.commit()
        refreshed = await self._load_active_cart(retailer.id, shopper.id)
        logger.info(
            "cart.upserted",
            customer_handle=shopper.handle,
            channel_type=payload.channel_type,
            items_count=len(existing_by_product),
            subtotal=str(cart.subtotal_amount),
            mode=payload.mode.value,
        )
        return self._to_schema(refreshed, shopper=shopper, store=store, currency=retailer.currency)

    async def get_cart(
        self,
        customer_ref: str | uuid.UUID,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> CartResponse:
        """Retrieve a customer's persisted active cart (or empty active state)."""
        retailer = await resolve_retailer(self.session, retailer_code)
        shopper = await resolve_shopper(self.session, retailer.id, customer_ref)
        cart = await self._load_active_cart(retailer.id, shopper.id)
        store: Store | None = None
        if cart is not None:
            store = await self.session.scalar(select(Store).where(Store.id == cart.store_id))
        if store is None:
            store = await resolve_store(self.session, retailer.id, channel_type="ecommerce")
        return self._to_schema(cart, shopper=shopper, store=store, currency=retailer.currency)

    async def _load_active_cart(
        self, retailer_id: uuid.UUID, shopper_id: uuid.UUID
    ) -> Cart | None:
        return await self.session.scalar(
            select(Cart)
            .execution_options(populate_existing=True)
            .options(selectinload(Cart.items))
            .where(
                Cart.retailer_id == retailer_id,
                Cart.shopper_id == shopper_id,
                Cart.status == "active",
            )
            .order_by(Cart.updated_at.desc())
        )

    def _to_schema(
        self,
        cart: Cart | None,
        *,
        shopper: Shopper,
        store: Store,
        currency: str,
    ) -> CartResponse:
        if cart is None:
            return CartResponse(
                id=None,
                customer_id=shopper.id,
                customer_handle=shopper.handle,
                store_code=store.code,
                channel_type=store.channel_type,
                currency=currency,
                status="empty",
                applied_promotion_codes=[],
                applied_coupon_codes=[],
                subtotal_amount=Decimal("0.00"),
                discount_amount=Decimal("0.00"),
                total_amount=Decimal("0.00"),
                items=[],
                updated_at=None,
            )
        ordered_items = sorted(cart.items, key=lambda i: i.sku)
        return CartResponse(
            id=cart.id,
            customer_id=shopper.id,
            customer_handle=shopper.handle,
            store_code=store.code,
            channel_type=cart.channel_type,
            currency=cart.currency,
            status=cart.status,
            applied_promotion_codes=list(cart.applied_promotion_codes),
            applied_coupon_codes=list(cart.applied_coupon_codes),
            subtotal_amount=cart.subtotal_amount,
            discount_amount=cart.discount_amount,
            total_amount=cart.total_amount,
            items=[CartItemResponse.model_validate(item) for item in ordered_items],
            updated_at=cart.updated_at,
        )
