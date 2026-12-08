"""Shared omnichannel inventory domain service with VULNERABLE vs FIXED checkout locking."""

import asyncio
import uuid
from dataclasses import dataclass
from typing import ClassVar

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.app.database.base import utc_now
from backend.app.domains.inventory.models import Inventory
from backend.app.domains.products.models import Product
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_product,
    resolve_retailer,
    resolve_retailer_by_id,
)
from backend.app.domains.simulation.modes import SimulationMode
from backend.app.schemas.catalog import SharedInventoryItem

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class InventoryDeductionResult:
    """Outcome of deducting stock for an order line item."""

    inventory_id: uuid.UUID
    product_id: uuid.UUID
    sku: str
    previous_available: int
    new_available: int
    oversell_detected: bool


class InventoryService:
    """Manage shared ecommerce + physical store inventory with atomic or racy checkout paths."""

    _fixed_locks: ClassVar[dict[str, asyncio.Lock]] = {}

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @classmethod
    def _get_atomic_lock(cls, key: str) -> asyncio.Lock:
        lock = cls._fixed_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            cls._fixed_locks[key] = lock
        return lock

    def _to_schema(self, inv: Inventory, product: Product) -> SharedInventoryItem:
        return SharedInventoryItem(
            id=inv.id,
            product_id=product.id,
            sku=product.sku,
            product_name=product.name,
            category=product.category,
            channel_scope=inv.channel_scope,
            is_shared_pool=inv.is_shared_pool,
            online_enabled=inv.online_enabled,
            physical_store_enabled=inv.physical_store_enabled,
            total_quantity=inv.total_quantity,
            reserved_quantity=inv.reserved_quantity,
            allocated_quantity=inv.allocated_quantity,
            safety_buffer=inv.safety_buffer,
            available_quantity=inv.available_quantity,
            updated_at=inv.updated_at,
        )

    async def list_inventory(
        self,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
        retailer_id: uuid.UUID | None = None,
    ) -> list[SharedInventoryItem]:
        """List shared omnichannel inventory positions for all products."""
        retailer = (
            await resolve_retailer_by_id(self.session, retailer_id)
            if retailer_id is not None
            else await resolve_retailer(self.session, retailer_code)
        )
        stmt = (
            select(Inventory, Product)
            .join(Product, Inventory.product_id == Product.id)
            .where(Inventory.retailer_id == retailer.id)
            .order_by(Product.sku.asc())
        )
        rows = (await self.session.execute(stmt)).all()
        return [self._to_schema(inv, prod) for inv, prod in rows]

    async def get_inventory_by_product(
        self,
        product_ref: str | uuid.UUID,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
        retailer_id: uuid.UUID | None = None,
    ) -> SharedInventoryItem:
        """Fetch shared inventory position for a specific product UUID or SKU."""
        retailer = (
            await resolve_retailer_by_id(self.session, retailer_id)
            if retailer_id is not None
            else await resolve_retailer(self.session, retailer_code)
        )
        product = await resolve_product(self.session, retailer.id, product_ref)
        inv = await self._load_inventory_row(retailer.id, product.id)
        return self._to_schema(inv, product)

    async def ensure_channel_stock(
        self,
        *,
        retailer_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity: int,
        channel_type: str,
    ) -> Inventory:
        """Verify channel eligibility and available stock without mutating balances."""
        inv = await self._load_inventory_row(retailer_id, product_id)
        self._validate_channel_enabled(inv, channel_type)
        if inv.available_quantity < quantity:
            raise ConflictError(
                message=(
                    f"Insufficient shared stock: requested {quantity}, "
                    f"available {inv.available_quantity}."
                ),
                code="INSUFFICIENT_INVENTORY",
            )
        return inv

    async def reserve_for_checkout(
        self,
        *,
        retailer_id: uuid.UUID,
        product: Product,
        quantity: int,
        channel_type: str,
        mode: SimulationMode,
        race_delay_ms: int = 20,
    ) -> InventoryDeductionResult:
        """Deduct shared stock atomically (FIXED) or via racy TOCTOU path (VULNERABLE)."""
        if quantity <= 0:
            raise ValidationAppError(
                message="Checkout quantity must be positive.",
                code="INVALID_QUANTITY",
            )

        if mode == SimulationMode.VULNERABLE:
            return await self._deduct_vulnerable_toctou(
                retailer_id=retailer_id,
                product=product,
                quantity=quantity,
                channel_type=channel_type,
                race_delay_ms=race_delay_ms,
            )

        return await self._deduct_fixed_atomic(
            retailer_id=retailer_id,
            product=product,
            quantity=quantity,
            channel_type=channel_type,
        )

    async def restock_inventory(
        self,
        *,
        retailer_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity: int,
    ) -> Inventory:
        """Atomically restock returned units back into the shared omnichannel pool."""
        if quantity <= 0:
            raise ValidationAppError(
                message="Restock quantity must be positive.",
                code="INVALID_QUANTITY",
            )

        inv = await self._load_inventory_row(retailer_id, product_id)
        new_allocated = max(0, inv.allocated_quantity - quantity)
        new_available = inv.available_quantity + quantity
        new_total = max(inv.total_quantity, new_available + new_allocated + inv.reserved_quantity)

        await self.session.execute(
            update(Inventory)
            .where(Inventory.id == inv.id)
            .values(
                allocated_quantity=new_allocated,
                available_quantity=new_available,
                total_quantity=new_total,
                version=Inventory.version + 1,
                updated_at=utc_now(),
            )
        )
        await self.session.execute(
            update(Product)
            .where(Product.id == product_id)
            .values(available_inventory=new_available, updated_at=utc_now())
        )
        await self.session.flush()
        refreshed = await self._load_inventory_row(retailer_id, product_id)
        await self.session.refresh(refreshed)
        return refreshed

    async def _deduct_fixed_atomic(
        self,
        *,
        retailer_id: uuid.UUID,
        product: Product,
        quantity: int,
        channel_type: str,
    ) -> InventoryDeductionResult:
        lock_key = f"{retailer_id}:{product.id}"
        async with self._get_atomic_lock(lock_key):
            inv = await self._load_inventory_row(retailer_id, product.id)
            self._validate_channel_enabled(inv, channel_type)
            prev_avail = inv.available_quantity

            now = utc_now()
            result = await self.session.execute(
                update(Inventory)
                .where(
                    Inventory.id == inv.id,
                    Inventory.available_quantity >= quantity,
                )
                .values(
                    available_quantity=Inventory.available_quantity - quantity,
                    allocated_quantity=Inventory.allocated_quantity + quantity,
                    version=Inventory.version + 1,
                    updated_at=now,
                )
            )
            affected_rows: int = int(getattr(result, "rowcount", 0) or 0)
            if affected_rows != 1:
                raise ConflictError(
                    message=(
                        f"Atomic stock reservation failed for SKU '{product.sku}': "
                        f"requested {quantity}, available {prev_avail}."
                    ),
                    code="INSUFFICIENT_INVENTORY",
                )

            new_avail = prev_avail - quantity
            await self.session.execute(
                update(Product)
                .where(Product.id == product.id)
                .values(available_inventory=new_avail, updated_at=now)
            )
            await self.session.flush()

            logger.info(
                "inventory.atomic_deducted",
                sku=product.sku,
                channel_type=channel_type,
                quantity=quantity,
                previous_available=prev_avail,
                new_available=new_avail,
            )
            return InventoryDeductionResult(
                inventory_id=inv.id,
                product_id=product.id,
                sku=product.sku,
                previous_available=prev_avail,
                new_available=new_avail,
                oversell_detected=False,
            )

    async def _deduct_vulnerable_toctou(
        self,
        *,
        retailer_id: uuid.UUID,
        product: Product,
        quantity: int,
        channel_type: str,
        race_delay_ms: int,
    ) -> InventoryDeductionResult:
        """Intentionally flawed check-then-act deduction for controlled race simulation."""
        inv = await self._load_inventory_row(retailer_id, product.id)
        self._validate_channel_enabled(inv, channel_type)
        snapshot_available = inv.available_quantity
        snapshot_allocated = inv.allocated_quantity

        if snapshot_available < quantity:
            raise ConflictError(
                message=(
                    f"Insufficient shared stock: requested {quantity}, "
                    f"available {snapshot_available}."
                ),
                code="INSUFFICIENT_INVENTORY",
            )

        # End read snapshot cleanly before yielding so concurrent SQLite connections do not
        # hit a deferred SHARED->RESERVED upgrade deadlock, exposing the TOCTOU window cleanly.
        product_id = product.id
        sku = product.sku
        inv_id = inv.id
        await self.session.rollback()

        if race_delay_ms > 0:
            await asyncio.sleep(race_delay_ms / 1000.0)

        # Check live quantity right before writing solely to emit simulation diagnostics;
        # the vulnerable code still overwrites blindly using the stale snapshot values.
        live_available = await self.session.scalar(
            select(Inventory.available_quantity).where(Inventory.id == inv_id)
        )
        oversell_detected = live_available is None or live_available < quantity

        new_available = max(0, snapshot_available - quantity)
        new_allocated = snapshot_allocated + quantity
        now = utc_now()

        await self.session.execute(
            update(Inventory)
            .where(Inventory.id == inv_id)
            .values(
                available_quantity=new_available,
                allocated_quantity=new_allocated,
                version=Inventory.version + 1,
                updated_at=now,
            )
        )
        await self.session.execute(
            update(Product)
            .where(Product.id == product_id)
            .values(available_inventory=new_available, updated_at=now)
        )
        await self.session.flush()

        logger.warning(
            "inventory.vulnerable_deduction",
            sku=sku,
            channel_type=channel_type,
            quantity=quantity,
            snapshot_available=snapshot_available,
            live_available=live_available,
            oversell_detected=oversell_detected,
        )
        return InventoryDeductionResult(
            inventory_id=inv_id,
            product_id=product_id,
            sku=sku,
            previous_available=snapshot_available,
            new_available=new_available,
            oversell_detected=oversell_detected,
        )

    async def _load_inventory_row(
        self, retailer_id: uuid.UUID, product_id: uuid.UUID
    ) -> Inventory:
        inv = await self.session.scalar(
            select(Inventory).where(
                Inventory.retailer_id == retailer_id,
                Inventory.product_id == product_id,
                Inventory.channel_scope == "shared_omnichannel",
            )
        )
        if inv is None:
            raise NotFoundError(
                message=f"Shared inventory record for product '{product_id}' not found.",
                code="INVENTORY_NOT_FOUND",
            )
        return inv

    def _validate_channel_enabled(self, inv: Inventory, channel_type: str) -> None:
        if channel_type == "ecommerce" and not inv.online_enabled:
            raise ValidationAppError(
                message="Product is disabled for ecommerce sales.",
                code="CHANNEL_DISABLED",
            )
        if channel_type == "physical_store" and not inv.physical_store_enabled:
            raise ValidationAppError(
                message="Product is disabled for physical store sales.",
                code="CHANNEL_DISABLED",
            )
