"""Product catalog domain service backed by SQLite."""

import uuid

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.domains.products.models import Product
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_product,
    resolve_retailer,
    resolve_retailer_by_id,
)
from backend.app.schemas.catalog import ProductSummary

logger = structlog.get_logger(__name__)


class ProductService:
    """Read and query canonical retail products stored in SQLite."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_products(
        self,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
        category: str | None = None,
        active_only: bool = True,
        retailer_id: uuid.UUID | None = None,
    ) -> list[ProductSummary]:
        """List products for a retailer ordered deterministically by SKU."""
        retailer = (
            await resolve_retailer_by_id(self.session, retailer_id)
            if retailer_id is not None
            else await resolve_retailer(self.session, retailer_code)
        )
        stmt = select(Product).where(Product.retailer_id == retailer.id)
        if active_only:
            stmt = stmt.where(Product.is_active.is_(True))
        if category:
            stmt = stmt.where(Product.category == category)
        stmt = stmt.order_by(Product.sku.asc())

        rows = list((await self.session.scalars(stmt)).all())
        logger.debug(
            "products.listed",
            retailer_code=retailer.code,
            count=len(rows),
            category=category,
        )
        return [ProductSummary.model_validate(item) for item in rows]

    async def get_product(
        self,
        product_ref: str | uuid.UUID,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
        retailer_id: uuid.UUID | None = None,
    ) -> ProductSummary:
        """Fetch a single product by UUID or SKU within retailer scope."""
        retailer = (
            await resolve_retailer_by_id(self.session, retailer_id)
            if retailer_id is not None
            else await resolve_retailer(self.session, retailer_code)
        )
        product = await resolve_product(self.session, retailer.id, product_ref)
        return ProductSummary.model_validate(product)
