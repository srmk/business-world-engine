"""Tenant-scoped product and shared-inventory management operations."""

import csv
import io
import uuid
from decimal import ROUND_DOWN, Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.app.database.base import utc_now
from backend.app.domains.inventory.models import Inventory
from backend.app.domains.inventory.movement_models import InventoryMovement
from backend.app.domains.orders.models import Order, OrderItem
from backend.app.domains.products.management_schemas import (
    InventoryMovementSummary,
    ProductActivityResponse,
    ProductCatalogPage,
    ProductImportResult,
    ProductManagementItem,
    ProductManagementSummary,
    ProductSaleSummary,
    ProductUpsertRequest,
)
from backend.app.domains.products.models import Product
from backend.app.domains.retailers.models import Retailer

CSV_HEADERS = (
    "sku",
    "name",
    "category",
    "description",
    "cost_price",
    "selling_price",
    "available_stock",
    "safety_buffer",
    "minimum_margin_percent",
    "normal_price_min",
    "normal_price_max",
    "online_enabled",
    "physical_store_enabled",
)
MAX_CSV_BYTES = 1_000_000
MAX_CSV_ROWS = 500
_CENT = Decimal("0.01")


class ProductManagementService:
    """Manage catalog data using the authenticated retailer as the tenant boundary."""

    def __init__(
        self,
        session: AsyncSession,
        retailer_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> None:
        self.session = session
        self.retailer_id = retailer_id
        self.actor_user_id = actor_user_id

    async def list_page(
        self,
        *,
        search: str | None,
        category: str | None,
        stock_status: str,
        product_status: str,
        sort_by: str,
        sort_order: str,
        page: int,
        page_size: int,
    ) -> ProductCatalogPage:
        retailer = await self._retailer()
        base = (
            select(Product, Inventory)
            .outerjoin(
                Inventory,
                (Inventory.product_id == Product.id)
                & (Inventory.retailer_id == self.retailer_id)
                & (Inventory.channel_scope == "shared_omnichannel"),
            )
            .where(Product.retailer_id == self.retailer_id)
        )
        if search:
            needle = f"%{search.strip()}%"
            base = base.where(
                or_(Product.name.ilike(needle), Product.sku.ilike(needle))
            )
        if category:
            base = base.where(Product.category == category)
        if product_status == "active":
            base = base.where(Product.is_active.is_(True))
        elif product_status == "inactive":
            base = base.where(Product.is_active.is_(False))
        if stock_status == "in_stock":
            base = base.where(Inventory.available_quantity > 0)
        elif stock_status == "low_stock":
            base = base.where(
                Inventory.available_quantity > 0,
                Inventory.available_quantity <= Inventory.safety_buffer,
            )
        elif stock_status == "out_of_stock":
            base = base.where(Inventory.available_quantity == 0)
        if stock_status != "all" and product_status == "all":
            base = base.where(Product.is_active.is_(True))

        sort_columns = {
            "name": Product.name,
            "price": Product.current_selling_price,
            "stock": Inventory.available_quantity,
        }
        order_column = sort_columns[sort_by]
        order_expression = order_column.asc() if sort_order == "asc" else order_column.desc()
        total_items = int(
            await self.session.scalar(select(func.count()).select_from(base.subquery())) or 0
        )
        rows = list(
            (
                await self.session.execute(
                    base.order_by(order_expression, Product.sku.asc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        all_categories = list(
            (
                await self.session.scalars(
                    select(Product.category)
                    .where(Product.retailer_id == self.retailer_id)
                    .distinct()
                    .order_by(Product.category.asc())
                )
            ).all()
        )
        summary = await self._summary()
        return ProductCatalogPage(
            items=[self._to_item(product, inventory) for product, inventory in rows],
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=(total_items + page_size - 1) // page_size,
            categories=all_categories,
            retailer_name=retailer.name,
            currency=retailer.currency,
            shared_inventory_enabled=retailer.shared_inventory_enabled,
            summary=summary,
        )

    async def create_product(self, payload: ProductUpsertRequest) -> ProductManagementItem:
        await self._ensure_shared_inventory()
        existing_id = await self.session.scalar(
            select(Product.id).where(
                Product.retailer_id == self.retailer_id,
                func.lower(Product.sku) == payload.sku.lower(),
            )
        )
        if existing_id is not None:
            raise ConflictError(
                message=f"A product with SKU '{payload.sku}' already exists.",
                code="DUPLICATE_SKU",
            )
        product = self._new_product(payload)
        self.session.add(product)
        try:
            await self.session.flush()
            inventory = Inventory(
                retailer_id=self.retailer_id,
                product_id=product.id,
                channel_scope="shared_omnichannel",
                is_shared_pool=True,
                online_enabled=payload.online_enabled,
                physical_store_enabled=payload.physical_store_enabled,
                total_quantity=payload.available_stock,
                reserved_quantity=0,
                allocated_quantity=0,
                safety_buffer=payload.safety_buffer,
                available_quantity=payload.available_stock,
                version=1,
            )
            self.session.add(inventory)
            self._add_movement(
                product.id,
                "stock_added",
                payload.available_stock,
                0,
                payload.available_stock,
                "catalog_create",
            )
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                message=f"A product with SKU '{payload.sku}' already exists.",
                code="DUPLICATE_SKU",
            ) from exc
        await self.session.refresh(product)
        await self.session.refresh(inventory)
        return self._to_item(product, inventory)

    async def update_product(
        self,
        product_id: uuid.UUID,
        payload: ProductUpsertRequest,
    ) -> ProductManagementItem:
        await self._ensure_shared_inventory()
        product, inventory = await self._get_product_inventory(product_id)
        existing_id = await self.session.scalar(
            select(Product.id).where(
                Product.retailer_id == self.retailer_id,
                func.lower(Product.sku) == payload.sku.lower(),
                Product.id != product.id,
            )
        )
        if existing_id is not None:
            raise ConflictError(
                message=f"A product with SKU '{payload.sku}' already exists.",
                code="DUPLICATE_SKU",
            )
        prior_available = inventory.available_quantity
        updated = await self._update_inventory_position(inventory, payload)
        if int(getattr(updated, "rowcount", 0) or 0) != 1:
            await self.session.rollback()
            raise ConflictError(
                message="Inventory changed while this product was being edited. Refresh and retry.",
                code="INVENTORY_CONCURRENT_UPDATE",
            )
        product.sku = payload.sku
        product.name = payload.name
        product.category = payload.category
        product.description = payload.description
        product.cost_price = payload.cost_price
        product.normal_selling_price = payload.selling_price
        product.minimum_permitted_price = payload.normal_price_min
        product.maximum_permitted_price = payload.normal_price_max
        product.current_selling_price = payload.selling_price
        product.available_inventory = payload.available_stock
        if prior_available != payload.available_stock:
            self._add_movement(
                product.id,
                "stock_adjustment",
                payload.available_stock - prior_available,
                prior_available,
                payload.available_stock,
                "manual_adjustment",
            )
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                message=f"A product with SKU '{payload.sku}' already exists.",
                code="DUPLICATE_SKU",
            ) from exc
        await self.session.refresh(product)
        await self.session.refresh(inventory)
        return self._to_item(product, inventory)

    async def archive_product(self, product_id: uuid.UUID) -> None:
        await self.set_product_active(product_id, False)

    async def set_product_active(self, product_id: uuid.UUID, is_active: bool) -> None:
        product = await self.session.scalar(
            select(Product).where(
                Product.id == product_id,
                Product.retailer_id == self.retailer_id,
            )
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        product.is_active = is_active
        product.updated_at = utc_now()
        await self.session.commit()

    async def product_activity(self, product_id: uuid.UUID) -> ProductActivityResponse:
        product, inventory = await self._get_product_inventory(product_id)
        movements = list(
            (
                await self.session.scalars(
                    select(InventoryMovement)
                    .where(
                        InventoryMovement.retailer_id == self.retailer_id,
                        InventoryMovement.product_id == product.id,
                    )
                    .order_by(InventoryMovement.created_at.desc())
                    .limit(20)
                )
            ).all()
        )
        sales = (
            await self.session.execute(
                select(Order, OrderItem)
                .join(OrderItem, OrderItem.order_id == Order.id)
                .where(
                    Order.retailer_id == self.retailer_id,
                    OrderItem.product_id == product.id,
                )
                .order_by(Order.created_at.desc())
                .limit(10)
            )
        ).all()
        return ProductActivityResponse(
            movements=[
                InventoryMovementSummary.model_validate(movement) for movement in movements
            ],
            recent_sales=[
                ProductSaleSummary(
                    order_id=order.id,
                    order_number=order.order_number,
                    channel_type=order.channel_type,
                    status=order.status,
                    quantity=item.quantity,
                    unit_paid_price=item.unit_paid_price,
                    created_at=order.created_at,
                )
                for order, item in sales
            ],
            current_reserved_quantity=inventory.reserved_quantity,
            reservation_history_available=False,
        )

    async def get_product(self, product_id: uuid.UUID) -> ProductManagementItem:
        product, inventory = await self._get_product_inventory(product_id)
        return self._to_item(product, inventory)

    async def import_csv(self, raw_csv: bytes) -> ProductImportResult:
        if len(raw_csv) > MAX_CSV_BYTES:
            raise ValidationAppError(
                message=f"CSV file exceeds the {MAX_CSV_BYTES // 1000} KB limit.",
                code="CSV_FILE_TOO_LARGE",
            )
        try:
            text = raw_csv.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text, newline=""))
            headers = tuple(reader.fieldnames or ())
        except (UnicodeDecodeError, csv.Error) as exc:
            raise ValidationAppError(
                message="CSV must be a valid UTF-8 comma-separated file.",
                code="INVALID_CSV",
            ) from exc
        missing_headers = [header for header in CSV_HEADERS if header not in headers]
        if missing_headers:
            raise ValidationAppError(
                message=f"CSV is missing required columns: {', '.join(missing_headers)}.",
                code="CSV_MISSING_COLUMNS",
            )

        payloads: list[ProductUpsertRequest] = []
        seen_skus: set[str] = set()
        row_errors: list[dict[str, Any]] = []
        for row_number, row in enumerate(reader, start=2):
            if row_number > MAX_CSV_ROWS + 1:
                raise ValidationAppError(
                    message=f"CSV may contain at most {MAX_CSV_ROWS} product rows.",
                    code="CSV_TOO_MANY_ROWS",
                )
            try:
                payload = ProductUpsertRequest.model_validate(
                    {
                        **row,
                        "available_stock": int(row["available_stock"]),
                        "safety_buffer": int(row["safety_buffer"]),
                        "online_enabled": _parse_csv_bool(row["online_enabled"]),
                        "physical_store_enabled": _parse_csv_bool(
                            row["physical_store_enabled"]
                        ),
                    }
                )
                normalized_sku = payload.sku.upper()
                if normalized_sku in seen_skus:
                    raise ValueError(f"SKU '{payload.sku}' appears more than once.")
                seen_skus.add(normalized_sku)
                payloads.append(payload)
            except (ValidationError, ValueError, TypeError) as exc:
                message = (
                    "; ".join(error["msg"] for error in exc.errors())
                    if isinstance(exc, ValidationError)
                    else str(exc)
                )
                row_errors.append({"row": row_number, "message": message})
        if row_errors:
            raise ValidationAppError(
                message="CSV contains invalid product rows. No products were imported.",
                details=row_errors[:25],
                code="CSV_VALIDATION_FAILED",
            )
        if not payloads:
            raise ValidationAppError(
                message="CSV does not contain any product rows.",
                code="CSV_EMPTY",
            )

        await self._ensure_shared_inventory()
        created_count = 0
        updated_count = 0
        try:
            for payload in payloads:
                existing = await self.session.scalar(
                    select(Product).where(
                        Product.retailer_id == self.retailer_id,
                        func.lower(Product.sku) == payload.sku.lower(),
                    )
                )
                if existing is None:
                    product = self._new_product(payload)
                    self.session.add(product)
                    await self.session.flush()
                    inventory = Inventory(
                        retailer_id=self.retailer_id,
                        product_id=product.id,
                        channel_scope="shared_omnichannel",
                        is_shared_pool=True,
                        online_enabled=payload.online_enabled,
                        physical_store_enabled=payload.physical_store_enabled,
                        total_quantity=payload.available_stock,
                        reserved_quantity=0,
                        allocated_quantity=0,
                        safety_buffer=payload.safety_buffer,
                        available_quantity=payload.available_stock,
                        version=1,
                    )
                    self.session.add(inventory)
                    self._add_movement(
                        product.id,
                        "stock_added",
                        payload.available_stock,
                        0,
                        payload.available_stock,
                        "csv_import",
                    )
                    created_count += 1
                else:
                    await self._apply_update(existing, payload)
                    updated_count += 1
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                message="CSV import conflicts with existing product data. No rows were imported.",
                code="CSV_IMPORT_CONFLICT",
            ) from exc
        return ProductImportResult(created_count=created_count, updated_count=updated_count)

    async def export_csv(self) -> str:
        rows = (
            await self.session.execute(
                select(Product, Inventory)
                .outerjoin(
                    Inventory,
                    (Inventory.product_id == Product.id)
                    & (Inventory.retailer_id == self.retailer_id)
                    & (Inventory.channel_scope == "shared_omnichannel"),
                )
                .where(Product.retailer_id == self.retailer_id)
                .order_by(Product.sku.asc())
            )
        ).all()
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=CSV_HEADERS)
        writer.writeheader()
        for product, inventory in rows:
            margin = _margin_percent(product.cost_price, product.minimum_permitted_price)
            writer.writerow(
                {
                    "sku": product.sku,
                    "name": product.name,
                    "category": product.category,
                    "description": product.description,
                    "cost_price": product.cost_price,
                    "selling_price": product.current_selling_price,
                    "available_stock": inventory.available_quantity if inventory else 0,
                    "safety_buffer": inventory.safety_buffer if inventory else 0,
                    "minimum_margin_percent": margin,
                    "normal_price_min": product.minimum_permitted_price,
                    "normal_price_max": product.maximum_permitted_price,
                    "online_enabled": str(bool(inventory and inventory.online_enabled)).lower(),
                    "physical_store_enabled": str(
                        bool(inventory and inventory.physical_store_enabled)
                    ).lower(),
                }
            )
        return output.getvalue()

    async def _summary(self) -> ProductManagementSummary:
        rows = (
            await self.session.execute(
                select(Product, Inventory)
                .outerjoin(
                    Inventory,
                    (Inventory.product_id == Product.id)
                    & (Inventory.retailer_id == self.retailer_id)
                    & (Inventory.channel_scope == "shared_omnichannel"),
                )
                .where(Product.retailer_id == self.retailer_id)
            )
        ).all()
        total_stock = 0
        low_stock = 0
        out_of_stock = 0
        inventory_value = Decimal("0.00")
        for product, inventory in rows:
            available = inventory.available_quantity if inventory is not None else 0
            on_hand = (
                available + inventory.reserved_quantity
                if inventory is not None
                else 0
            )
            total_stock += on_hand
            inventory_value += product.cost_price * on_hand
            if product.is_active:
                if available == 0:
                    out_of_stock += 1
                elif inventory is not None and available <= inventory.safety_buffer:
                    low_stock += 1
        return ProductManagementSummary(
            total_products=len(rows),
            total_stock_units=total_stock,
            low_stock_products=low_stock,
            out_of_stock_products=out_of_stock,
            inventory_value=inventory_value.quantize(_CENT),
        )

    async def _retailer(self) -> Retailer:
        retailer = await self.session.get(Retailer, self.retailer_id)
        if retailer is None:
            raise NotFoundError(message="Retailer not found.", code="RETAILER_NOT_FOUND")
        return retailer

    async def _ensure_shared_inventory(self) -> None:
        retailer = await self._retailer()
        if not retailer.shared_inventory_enabled:
            raise ConflictError(
                message=(
                    "Product stock management currently supports shared inventory only. "
                    "This retailer uses a separate or warehouse-based inventory model."
                ),
                code="INVENTORY_MODEL_UNSUPPORTED",
            )

    async def _get_product_inventory(
        self, product_id: uuid.UUID
    ) -> tuple[Product, Inventory]:
        product = await self.session.scalar(
            select(Product).where(
                Product.id == product_id,
                Product.retailer_id == self.retailer_id,
            )
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        inventory = await self.session.scalar(
            select(Inventory).where(
                Inventory.retailer_id == self.retailer_id,
                Inventory.product_id == product.id,
                Inventory.channel_scope == "shared_omnichannel",
            )
        )
        if inventory is None:
            raise NotFoundError(
                message="Shared inventory record for this product was not found.",
                code="INVENTORY_NOT_FOUND",
            )
        return product, inventory

    def _new_product(self, payload: ProductUpsertRequest) -> Product:
        return Product(
            retailer_id=self.retailer_id,
            sku=payload.sku.strip(),
            name=payload.name.strip(),
            category=payload.category.strip(),
            description=payload.description.strip(),
            cost_price=payload.cost_price,
            normal_selling_price=payload.selling_price,
            minimum_permitted_price=payload.normal_price_min,
            maximum_permitted_price=payload.normal_price_max,
            current_selling_price=payload.selling_price,
            available_inventory=payload.available_stock,
            loyalty_eligible=True,
            is_active=True,
        )

    async def _apply_update(self, product: Product, payload: ProductUpsertRequest) -> None:
        inventory = await self.session.scalar(
            select(Inventory).where(
                Inventory.retailer_id == self.retailer_id,
                Inventory.product_id == product.id,
                Inventory.channel_scope == "shared_omnichannel",
            )
        )
        if inventory is None:
            raise NotFoundError(
                message=f"Shared inventory record for SKU '{product.sku}' was not found.",
                code="INVENTORY_NOT_FOUND",
            )
        old_available = inventory.available_quantity
        updated = await self._update_inventory_position(inventory, payload)
        if int(getattr(updated, "rowcount", 0) or 0) != 1:
            await self.session.rollback()
            raise ConflictError(
                message=f"Inventory for SKU '{product.sku}' changed during CSV import.",
                code="INVENTORY_CONCURRENT_UPDATE",
            )
        product.sku = payload.sku.strip()
        product.name = payload.name.strip()
        product.category = payload.category.strip()
        product.description = payload.description.strip()
        product.cost_price = payload.cost_price
        product.normal_selling_price = payload.selling_price
        product.minimum_permitted_price = payload.normal_price_min
        product.maximum_permitted_price = payload.normal_price_max
        product.current_selling_price = payload.selling_price
        product.available_inventory = payload.available_stock
        if old_available != payload.available_stock:
            self._add_movement(
                product.id,
                "stock_adjustment",
                payload.available_stock - old_available,
                old_available,
                payload.available_stock,
                "csv_import",
            )

    async def _update_inventory_position(
        self,
        inventory: Inventory,
        payload: ProductUpsertRequest,
    ):
        values = {
            "available_quantity": payload.available_stock,
            "total_quantity": payload.available_stock + inventory.reserved_quantity,
            "safety_buffer": payload.safety_buffer,
            "online_enabled": payload.online_enabled,
            "physical_store_enabled": payload.physical_store_enabled,
            "version": Inventory.version + 1,
            "updated_at": utc_now(),
        }
        with self.session.no_autoflush:
            result = await self.session.execute(
                update(Inventory)
                .where(
                    Inventory.id == inventory.id,
                    Inventory.version == inventory.version,
                )
                .values(**values)
                .execution_options(synchronize_session=False)
            )
        if int(getattr(result, "rowcount", 0) or 0) == 1:
            inventory.available_quantity = payload.available_stock
            inventory.total_quantity = payload.available_stock + inventory.reserved_quantity
            inventory.safety_buffer = payload.safety_buffer
            inventory.online_enabled = payload.online_enabled
            inventory.physical_store_enabled = payload.physical_store_enabled
            inventory.version += 1
            inventory.updated_at = values["updated_at"]
        return result

    def _add_movement(
        self,
        product_id: uuid.UUID,
        movement_type: str,
        quantity_delta: int,
        quantity_before: int,
        quantity_after: int,
        source: str,
    ) -> None:
        self.session.add(
            InventoryMovement(
                retailer_id=self.retailer_id,
                product_id=product_id,
                actor_user_id=self.actor_user_id,
                movement_type=movement_type,
                quantity_delta=quantity_delta,
                quantity_before=quantity_before,
                quantity_after=quantity_after,
                source=source,
            )
        )

    def _to_item(
        self,
        product: Product,
        inventory: Inventory | None,
    ) -> ProductManagementItem:
        available = inventory.available_quantity if inventory is not None else 0
        online_enabled = bool(inventory and inventory.online_enabled)
        physical_store_enabled = bool(inventory and inventory.physical_store_enabled)
        return ProductManagementItem(
            id=product.id,
            sku=product.sku,
            name=product.name,
            category=product.category,
            description=product.description,
            cost_price=product.cost_price,
            selling_price=product.current_selling_price,
            minimum_margin_percent=_margin_percent(
                product.cost_price, product.minimum_permitted_price
            ),
            normal_price_min=product.minimum_permitted_price,
            normal_price_max=product.maximum_permitted_price,
            available_stock=available,
            total_stock=(
                inventory.available_quantity + inventory.reserved_quantity
                if inventory is not None
                else 0
            ),
            reserved_quantity=inventory.reserved_quantity if inventory is not None else 0,
            allocated_quantity=inventory.allocated_quantity if inventory is not None else 0,
            safety_buffer=inventory.safety_buffer if inventory is not None else 0,
            online_enabled=online_enabled,
            physical_store_enabled=physical_store_enabled,
            online_available_quantity=available if online_enabled else None,
            physical_store_available_quantity=(
                available if physical_store_enabled else None
            ),
            is_active=product.is_active,
            created_at=product.created_at,
            updated_at=product.updated_at,
        )


def _margin_percent(cost_price: Decimal, minimum_price: Decimal) -> Decimal:
    if cost_price <= 0:
        return Decimal("0.00")
    return (
        (minimum_price - cost_price) / cost_price * Decimal("100")
    ).quantize(_CENT, rounding=ROUND_DOWN)


def _parse_csv_bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise ValueError("Channel enabled values must be true or false.")
