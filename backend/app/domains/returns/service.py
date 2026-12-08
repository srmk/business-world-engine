"""Cross-channel return domain service."""

import uuid

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.app.database.base import utc_now
from backend.app.domains.inventory.service import InventoryService
from backend.app.domains.orders.models import Order, OrderItem
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_order,
    resolve_product,
    resolve_retailer,
    resolve_store,
)
from backend.app.domains.returns.models import ReturnRecord
from backend.app.schemas.retail import CreateReturnRequest, ReturnResponse

logger = structlog.get_logger(__name__)


class ReturnService:
    """Process cross-channel item returns and optionally restock shared inventory."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.inventory_service = InventoryService(session)

    async def create_return(
        self,
        payload: CreateReturnRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> ReturnResponse:
        """Create a return against an existing order item and restock shared inventory."""
        retailer = await resolve_retailer(self.session, retailer_code)
        order = await resolve_order(self.session, retailer.id, payload.order_id)
        loaded_order = await self.session.scalar(
            select(Order).options(selectinload(Order.items)).where(Order.id == order.id)
        )
        assert loaded_order is not None

        if not loaded_order.items:
            raise ValidationAppError(
                message=f"Order '{loaded_order.order_number}' has no returnable line items.",
                code="ORDER_HAS_NO_ITEMS",
            )

        target_item = await self._resolve_order_item(
            retailer_id=retailer.id,
            order=loaded_order,
            order_item_id=payload.order_item_id,
            product_ref=payload.product_id,
        )
        return_store = await resolve_store(
            self.session,
            retailer.id,
            channel_type=payload.channel_type,
            store_code=payload.store_code,
        )

        returnable = target_item.quantity - target_item.returned_quantity
        if payload.quantity > returnable:
            raise ConflictError(
                message=(
                    f"Cannot return {payload.quantity} unit(s) of SKU '{target_item.sku}'; "
                    f"only {returnable} unit(s) remain returnable."
                ),
                code="RETURN_QUANTITY_EXCEEDED",
            )

        target_item.returned_quantity += payload.quantity
        target_item.updated_at = utc_now()

        if payload.restock:
            inv_after = await self.inventory_service.restock_inventory(
                retailer_id=retailer.id,
                product_id=target_item.product_id,
                quantity=payload.quantity,
            )
            avail_after = inv_after.available_quantity
        else:
            inv_row = await self.inventory_service.get_inventory_by_product(
                target_item.product_id, retailer_code=retailer.code
            )
            avail_after = inv_row.available_quantity

        all_returned = all(it.returned_quantity >= it.quantity for it in loaded_order.items)
        loaded_order.status = "returned" if all_returned else "partially_returned"
        loaded_order.updated_at = utc_now()

        ret_record = ReturnRecord(
            retailer_id=retailer.id,
            order_id=loaded_order.id,
            order_item_id=target_item.id,
            return_store_id=return_store.id,
            simulation_id=payload.simulation_id or loaded_order.simulation_id,
            shopper_id=loaded_order.shopper_id,
            channel_type=payload.channel_type,
            quantity=payload.quantity,
            reason=payload.reason,
            restocked=payload.restock,
            status="completed",
        )
        self.session.add(ret_record)
        await self.session.commit()
        await self.session.refresh(ret_record)

        logger.info(
            "return.created",
            order_number=loaded_order.order_number,
            sku=target_item.sku,
            channel_type=payload.channel_type,
            quantity=payload.quantity,
            restocked=payload.restock,
        )
        return ReturnResponse(
            id=ret_record.id,
            order_id=ret_record.order_id,
            order_item_id=ret_record.order_item_id,
            return_store_id=ret_record.return_store_id,
            channel_type=ret_record.channel_type,
            quantity=ret_record.quantity,
            reason=ret_record.reason,
            restocked=ret_record.restocked,
            status=ret_record.status,
            remaining_returnable_quantity=target_item.quantity - target_item.returned_quantity,
            shared_inventory_available_after=avail_after,
            created_at=ret_record.created_at,
        )

    async def _resolve_order_item(
        self,
        *,
        retailer_id: uuid.UUID,
        order: Order,
        order_item_id: uuid.UUID | None,
        product_ref: str | None,
    ) -> OrderItem:
        if order_item_id is not None:
            for item in order.items:
                if item.id == order_item_id:
                    return item
            raise NotFoundError(
                message=f"Order item '{order_item_id}' not found on order '{order.order_number}'.",
                code="ORDER_ITEM_NOT_FOUND",
            )

        if product_ref is not None:
            product = await resolve_product(self.session, retailer_id, product_ref)
            for item in order.items:
                if item.product_id == product.id:
                    return item
            raise NotFoundError(
                message=(
                    f"Product '{product_ref}' was not purchased on order '{order.order_number}'."
                ),
                code="ORDER_ITEM_NOT_FOUND",
            )

        if len(order.items) == 1:
            return order.items[0]

        raise ValidationAppError(
            message=(
                "Multiple line items exist on this order; specify 'order_item_id' or 'product_id'."
            ),
            code="AMBIGUOUS_RETURN_ITEM",
        )
