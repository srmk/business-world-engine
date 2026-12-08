"""Shared server-side entity resolution helpers scoped strictly to a retailer."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import NotFoundError
from backend.app.domains.agents.models import Shopper
from backend.app.domains.orders.models import Order
from backend.app.domains.products.models import Product
from backend.app.domains.retailers.models import Retailer, Store

DEFAULT_RETAILER_CODE = "URBANSTYLE"


def _try_parse_uuid(raw_value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(raw_value))
    except ValueError:
        return None


async def resolve_retailer(
    session: AsyncSession,
    retailer_code: str = DEFAULT_RETAILER_CODE,
) -> Retailer:
    """Fetch the active retailer by code or raise NotFoundError."""
    retailer = await session.scalar(
        select(Retailer).where(Retailer.code == retailer_code.upper())
    )
    if retailer is None:
        raise NotFoundError(
            message=f"Retailer '{retailer_code}' not found.",
            code="RETAILER_NOT_FOUND",
        )
    return retailer


async def resolve_retailer_by_id(
    session: AsyncSession,
    retailer_id: uuid.UUID,
) -> Retailer:
    """Fetch a retailer by its authenticated account's persisted ID."""
    retailer = await session.get(Retailer, retailer_id)
    if retailer is None:
        raise NotFoundError(message="Retailer not found.", code="RETAILER_NOT_FOUND")
    return retailer


async def resolve_store(
    session: AsyncSession,
    retailer_id: uuid.UUID,
    channel_type: str = "ecommerce",
    store_code: str | None = None,
) -> Store:
    """Resolve an active store/channel scoped to a retailer."""
    stmt = select(Store).where(Store.retailer_id == retailer_id, Store.is_active.is_(True))
    if store_code:
        stmt = stmt.where(Store.code == store_code)
    else:
        stmt = stmt.where(Store.channel_type == channel_type)
    store = await session.scalar(stmt.order_by(Store.created_at.asc()))
    if store is None:
        target = store_code or channel_type
        raise NotFoundError(
            message=f"Active store for '{target}' not found for retailer.",
            code="STORE_NOT_FOUND",
        )
    return store


async def resolve_product(
    session: AsyncSession,
    retailer_id: uuid.UUID,
    product_ref: str | uuid.UUID,
) -> Product:
    """Resolve a product by UUID or SKU strictly within the retailer scope."""
    parsed_uuid = (
        product_ref if isinstance(product_ref, uuid.UUID) else _try_parse_uuid(product_ref)
    )
    stmt = select(Product).where(Product.retailer_id == retailer_id)
    if parsed_uuid is not None:
        stmt = stmt.where(Product.id == parsed_uuid)
    else:
        stmt = stmt.where(Product.sku == str(product_ref))
    product = await session.scalar(stmt)
    if product is None:
        raise NotFoundError(
            message=f"Product '{product_ref}' not found.",
            code="PRODUCT_NOT_FOUND",
        )
    return product


async def resolve_shopper(
    session: AsyncSession,
    retailer_id: uuid.UUID,
    customer_ref: str | uuid.UUID,
) -> Shopper:
    """Resolve a customer (Shopper) by UUID or handle strictly within the retailer scope."""
    parsed_uuid = (
        customer_ref if isinstance(customer_ref, uuid.UUID) else _try_parse_uuid(customer_ref)
    )
    stmt = select(Shopper).where(Shopper.retailer_id == retailer_id)
    if parsed_uuid is not None:
        stmt = stmt.where(Shopper.id == parsed_uuid)
    else:
        ref = str(customer_ref)
        stmt = stmt.where(or_(Shopper.handle == ref, Shopper.customer_id == ref))
    shopper = await session.scalar(stmt)
    if shopper is None:
        raise NotFoundError(
            message=f"Customer '{customer_ref}' not found.",
            code="CUSTOMER_NOT_FOUND",
        )
    return shopper


async def resolve_order(
    session: AsyncSession,
    retailer_id: uuid.UUID,
    order_ref: str | uuid.UUID,
) -> Order:
    """Resolve an order by UUID or order_number strictly within the retailer scope."""
    parsed_uuid = order_ref if isinstance(order_ref, uuid.UUID) else _try_parse_uuid(order_ref)
    stmt = select(Order).where(Order.retailer_id == retailer_id)
    if parsed_uuid is not None:
        stmt = stmt.where(Order.id == parsed_uuid)
    else:
        stmt = stmt.where(Order.order_number == str(order_ref))
    order = await session.scalar(stmt)
    if order is None:
        raise NotFoundError(
            message=f"Order '{order_ref}' not found.",
            code="ORDER_NOT_FOUND",
        )
    return order
