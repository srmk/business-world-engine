"""Tenant-scoped repositories for canonical retail entities and immutable snapshots."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.base import utc_now
from backend.app.modules.canonical_data.models import (
    Coupon,
    DigitalTwinSnapshot,
    InventoryPosition,
    LoyaltyAccount,
    LoyaltyEntry,
    Order,
    OrderLine,
    Price,
    Product,
    ProductVariant,
    Promotion,
    Refund,
    ReturnRecord,
)
from backend.app.modules.locations.models import BusinessLocation
from integrations.base.canonical_schemas import (
    CANONICAL_SCHEMA_VERSION,
    parse_decimal_value,
    parse_int_value,
)


def _json_safe(record: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in record.items():
        if isinstance(v, (Decimal, datetime)):
            out[k] = v.isoformat() if isinstance(v, datetime) else str(v)
        else:
            out[k] = v
    return out


class CanonicalDataRepository:
    """Strictly tenant-scoped persistence for normalized canonical retail records."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert_product(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> Product:
        source_id = str(data["source_product_id"])
        existing = self.session.scalar(
            select(Product).where(
                Product.tenant_id == tenant_id,
                Product.source_system == source_system,
                Product.source_record_id == source_id,
            )
        )
        now = utc_now()
        if existing is None:
            obj = Product(
                tenant_id=tenant_id,
                source_system=source_system,
                source_record_id=source_id,
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                sku_code=str(data["sku_code"]),
                name=str(data["name"]),
                brand=data.get("brand"),
                category=data.get("category"),
                status=data.get("status") or "active",
                source_updated_at=data.get("source_updated_at"),
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.sku_code = str(data["sku_code"])
        existing.name = str(data["name"])
        existing.brand = data.get("brand")
        existing.category = data.get("category")
        existing.status = data.get("status") or "active"
        existing.sync_run_id = sync_run_id
        existing.mapping_version = mapping_version
        existing.source_updated_at = data.get("source_updated_at")
        existing.ingested_at = now
        existing.raw_payload = _json_safe(raw_payload)
        self.session.flush()
        return existing

    def upsert_variant(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> ProductVariant:
        sku = str(data["sku"])
        source_product_id = str(data["source_product_id"])
        parent = self.session.scalar(
            select(Product).where(
                Product.tenant_id == tenant_id,
                Product.source_record_id == source_product_id,
            )
        )
        existing = self.session.scalar(
            select(ProductVariant).where(
                ProductVariant.tenant_id == tenant_id,
                ProductVariant.sku == sku,
            )
        )
        raw_attrs = data.get("attributes")
        attrs: dict[str, Any] = raw_attrs if isinstance(raw_attrs, dict) else {}
        now = utc_now()
        if existing is None:
            obj = ProductVariant(
                tenant_id=tenant_id,
                product_id=parent.id if parent else None,
                source_product_id=source_product_id,
                sku=sku,
                title=str(data["title"]),
                attributes=attrs,
                source_system=source_system,
                source_record_id=str(data["source_variant_id"]),
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data.get("source_updated_at"),
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.product_id = parent.id if parent else existing.product_id
        existing.source_product_id = source_product_id
        existing.title = str(data["title"])
        existing.attributes = attrs
        existing.source_system = source_system
        existing.source_record_id = str(data["source_variant_id"])
        existing.sync_run_id = sync_run_id
        existing.mapping_version = mapping_version
        existing.source_updated_at = data.get("source_updated_at")
        existing.ingested_at = now
        existing.raw_payload = _json_safe(raw_payload)
        self.session.flush()
        return existing

    def upsert_inventory(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> InventoryPosition:
        sku = str(data["sku"])
        location_code = str(data["location_code"]).upper()
        variant = self.session.scalar(
            select(ProductVariant).where(
                ProductVariant.tenant_id == tenant_id, ProductVariant.sku == sku
            )
        )
        location = self.session.scalar(
            select(BusinessLocation).where(
                BusinessLocation.tenant_id == tenant_id, BusinessLocation.code == location_code
            )
        )
        existing = self.session.scalar(
            select(InventoryPosition).where(
                InventoryPosition.tenant_id == tenant_id,
                InventoryPosition.sku == sku,
                InventoryPosition.location_code == location_code,
            )
        )
        now = utc_now()
        on_hand = int(data["on_hand"])
        reserved = int(data.get("reserved") or 0)
        allocated = int(data.get("allocated") or 0)
        safety_stock = int(data.get("safety_stock") or 0)

        if existing is None:
            obj = InventoryPosition(
                tenant_id=tenant_id,
                variant_id=variant.id if variant else None,
                location_id=location.id if location else None,
                sku=sku,
                location_code=location_code,
                on_hand=on_hand,
                reserved=reserved,
                allocated=allocated,
                safety_stock=safety_stock,
                source_system=source_system,
                source_record_id=str(data["source_record_id"]),
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data.get("source_updated_at"),
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.variant_id = variant.id if variant else existing.variant_id
        existing.location_id = location.id if location else existing.location_id
        existing.on_hand = on_hand
        existing.reserved = reserved
        existing.allocated = allocated
        existing.safety_stock = safety_stock
        existing.source_system = source_system
        existing.source_record_id = str(data["source_record_id"])
        existing.sync_run_id = sync_run_id
        existing.mapping_version = mapping_version
        existing.source_updated_at = data.get("source_updated_at")
        existing.ingested_at = now
        existing.raw_payload = _json_safe(raw_payload)
        self.session.flush()
        return existing

    def upsert_price(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> Price:
        source_id = str(data["source_record_id"])
        sku = str(data["sku"])
        variant = self.session.scalar(
            select(ProductVariant).where(
                ProductVariant.tenant_id == tenant_id, ProductVariant.sku == sku
            )
        )
        existing = self.session.scalar(
            select(Price).where(
                Price.tenant_id == tenant_id,
                Price.source_system == source_system,
                Price.source_record_id == source_id,
            )
        )
        now = utc_now()
        if existing is None:
            obj = Price(
                tenant_id=tenant_id,
                variant_id=variant.id if variant else None,
                sku=sku,
                channel_code=str(data["channel_code"]).upper(),
                currency=str(data["currency"]).upper(),
                list_price=data["list_price"],
                sale_price=data.get("sale_price"),
                cost_basis=data.get("cost_basis"),
                effective_from=data.get("effective_from"),
                effective_to=data.get("effective_to"),
                source_system=source_system,
                source_record_id=source_id,
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data.get("source_updated_at"),
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.variant_id = variant.id if variant else existing.variant_id
        existing.sku = sku
        existing.channel_code = str(data["channel_code"]).upper()
        existing.currency = str(data["currency"]).upper()
        existing.list_price = data["list_price"]
        existing.sale_price = data.get("sale_price")
        existing.cost_basis = data.get("cost_basis")
        existing.effective_from = data.get("effective_from")
        existing.effective_to = data.get("effective_to")
        existing.sync_run_id = sync_run_id
        existing.mapping_version = mapping_version
        existing.source_updated_at = data.get("source_updated_at")
        existing.ingested_at = now
        existing.raw_payload = _json_safe(raw_payload)
        self.session.flush()
        return existing

    def upsert_promotion(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> Promotion:
        code = str(data["code"]).upper()
        existing = self.session.scalar(
            select(Promotion).where(Promotion.tenant_id == tenant_id, Promotion.code == code)
        )
        now = utc_now()
        stackable = bool(data["stackable"]) if data.get("stackable") is not None else False
        priority = int(data["priority"]) if data.get("priority") is not None else 100
        if existing is None:
            obj = Promotion(
                tenant_id=tenant_id,
                code=code,
                name=str(data["name"]),
                discount_type=str(data["discount_type"]),
                discount_value=data["discount_value"],
                stackable=stackable,
                priority=priority,
                starts_at=data.get("starts_at"),
                ends_at=data.get("ends_at"),
                source_system=source_system,
                source_record_id=str(data["source_record_id"]),
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data.get("source_updated_at"),
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.name = str(data["name"])
        existing.discount_type = str(data["discount_type"])
        existing.discount_value = data["discount_value"]
        existing.stackable = stackable
        existing.priority = priority
        existing.starts_at = data.get("starts_at")
        existing.ends_at = data.get("ends_at")
        existing.source_system = source_system
        existing.source_record_id = str(data["source_record_id"])
        existing.sync_run_id = sync_run_id
        existing.mapping_version = mapping_version
        existing.source_updated_at = data.get("source_updated_at")
        existing.ingested_at = now
        existing.raw_payload = _json_safe(raw_payload)
        self.session.flush()
        return existing

    def upsert_coupon(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> Coupon:
        code = str(data["code"]).upper()
        promo_code = str(data["promotion_code"]).upper()
        promo = self.session.scalar(
            select(Promotion).where(Promotion.tenant_id == tenant_id, Promotion.code == promo_code)
        )
        existing = self.session.scalar(
            select(Coupon).where(Coupon.tenant_id == tenant_id, Coupon.code == code)
        )
        now = utc_now()
        single_use = bool(data["single_use"]) if data.get("single_use") is not None else False
        if existing is None:
            obj = Coupon(
                tenant_id=tenant_id,
                promotion_id=promo.id if promo else None,
                code=code,
                promotion_code=promo_code,
                max_uses=data.get("max_uses"),
                per_customer_limit=data.get("per_customer_limit"),
                single_use=single_use,
                expires_at=data.get("expires_at"),
                source_system=source_system,
                source_record_id=str(data["source_record_id"]),
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data.get("source_updated_at"),
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.promotion_id = promo.id if promo else existing.promotion_id
        existing.promotion_code = promo_code
        existing.max_uses = data.get("max_uses")
        existing.per_customer_limit = data.get("per_customer_limit")
        existing.single_use = single_use
        existing.expires_at = data.get("expires_at")
        existing.sync_run_id = sync_run_id
        existing.mapping_version = mapping_version
        existing.source_updated_at = data.get("source_updated_at")
        existing.ingested_at = now
        existing.raw_payload = _json_safe(raw_payload)
        self.session.flush()
        return existing

    def upsert_order(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> Order:
        source_id = str(data["source_order_id"])
        existing = self.session.scalar(
            select(Order).where(
                Order.tenant_id == tenant_id,
                Order.source_system == source_system,
                Order.source_record_id == source_id,
            )
        )
        now = utc_now()
        discount_total = data.get("discount_total") or Decimal("0.0000")
        tax_total = data.get("tax_total") or Decimal("0.0000")
        if existing is None:
            order = Order(
                tenant_id=tenant_id,
                channel_code=str(data["channel_code"]).upper(),
                location_code=str(data["location_code"]).upper()
                if data.get("location_code")
                else None,
                currency=str(data["currency"]).upper(),
                subtotal=data["subtotal"],
                discount_total=discount_total,
                tax_total=tax_total,
                total=data["total"],
                status=str(data["status"]),
                ordered_at=data["ordered_at"],
                source_system=source_system,
                source_record_id=source_id,
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data["ordered_at"],
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(order)
            self.session.flush()
            lines_raw = data.get("lines")
            if isinstance(lines_raw, list):
                for line in lines_raw:
                    if isinstance(line, dict) and "sku" in line:
                        qty = parse_int_value(line.get("quantity", 1))
                        unit_price = parse_decimal_value(line.get("unit_price", "0"))
                        line_total = parse_decimal_value(
                            line.get("line_total", unit_price * qty)
                        )
                        self.session.add(
                            OrderLine(
                                tenant_id=tenant_id,
                                order_id=order.id,
                                sku=str(line["sku"]),
                                quantity=qty,
                                unit_price=unit_price,
                                line_total=line_total,
                            )
                        )
            self.session.flush()
            return order

        existing.status = str(data["status"])
        existing.total = data["total"]
        existing.sync_run_id = sync_run_id
        existing.mapping_version = mapping_version
        existing.ingested_at = now
        existing.raw_payload = _json_safe(raw_payload)
        self.session.flush()
        return existing

    def upsert_return(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> ReturnRecord:
        source_id = str(data["source_return_id"])
        source_order_id = str(data["source_order_id"])
        order = self.session.scalar(
            select(Order).where(
                Order.tenant_id == tenant_id, Order.source_record_id == source_order_id
            )
        )
        existing = self.session.scalar(
            select(ReturnRecord).where(
                ReturnRecord.tenant_id == tenant_id,
                ReturnRecord.source_system == source_system,
                ReturnRecord.source_record_id == source_id,
            )
        )
        now = utc_now()
        if existing is None:
            obj = ReturnRecord(
                tenant_id=tenant_id,
                order_id=order.id if order else None,
                source_order_id=source_order_id,
                sku=str(data["sku"]),
                quantity=int(data["quantity"]),
                reason=data.get("reason"),
                status=data.get("status") or "requested",
                returned_at=data["returned_at"],
                source_system=source_system,
                source_record_id=source_id,
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data["returned_at"],
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.status = data.get("status") or existing.status
        existing.sync_run_id = sync_run_id
        existing.ingested_at = now
        self.session.flush()
        return existing

    def upsert_refund(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> Refund:
        source_id = str(data["source_refund_id"])
        source_order_id = str(data["source_order_id"])
        order = self.session.scalar(
            select(Order).where(
                Order.tenant_id == tenant_id, Order.source_record_id == source_order_id
            )
        )
        existing = self.session.scalar(
            select(Refund).where(
                Refund.tenant_id == tenant_id,
                Refund.source_system == source_system,
                Refund.source_record_id == source_id,
            )
        )
        now = utc_now()
        if existing is None:
            obj = Refund(
                tenant_id=tenant_id,
                order_id=order.id if order else None,
                source_order_id=source_order_id,
                source_return_id=data.get("source_return_id"),
                amount=data["amount"],
                currency=str(data["currency"]).upper(),
                status=str(data["status"]),
                refunded_at=data["refunded_at"],
                source_system=source_system,
                source_record_id=source_id,
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data["refunded_at"],
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.status = str(data["status"])
        existing.amount = data["amount"]
        existing.sync_run_id = sync_run_id
        existing.ingested_at = now
        self.session.flush()
        return existing

    def upsert_loyalty_account(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> LoyaltyAccount:
        ref = str(data["external_customer_ref"])
        existing = self.session.scalar(
            select(LoyaltyAccount).where(
                LoyaltyAccount.tenant_id == tenant_id,
                LoyaltyAccount.external_customer_ref == ref,
            )
        )
        now = utc_now()
        if existing is None:
            obj = LoyaltyAccount(
                tenant_id=tenant_id,
                external_customer_ref=ref,
                points_balance=int(data["points_balance"]),
                tier=data.get("tier"),
                source_system=source_system,
                source_record_id=str(data["source_account_id"]),
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data.get("source_updated_at"),
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.points_balance = int(data["points_balance"])
        existing.tier = data.get("tier")
        existing.sync_run_id = sync_run_id
        existing.source_updated_at = data.get("source_updated_at")
        existing.ingested_at = now
        self.session.flush()
        return existing

    def upsert_loyalty_entry(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        data: dict[str, Any],
        raw_payload: dict[str, Any],
    ) -> LoyaltyEntry:
        source_id = str(data["source_entry_id"])
        ref = str(data["external_customer_ref"])
        account = self.session.scalar(
            select(LoyaltyAccount).where(
                LoyaltyAccount.tenant_id == tenant_id,
                LoyaltyAccount.external_customer_ref == ref,
            )
        )
        existing = self.session.scalar(
            select(LoyaltyEntry).where(
                LoyaltyEntry.tenant_id == tenant_id,
                LoyaltyEntry.source_system == source_system,
                LoyaltyEntry.source_record_id == source_id,
            )
        )
        now = utc_now()
        if existing is None:
            obj = LoyaltyEntry(
                tenant_id=tenant_id,
                account_id=account.id if account else None,
                external_customer_ref=ref,
                source_order_id=data.get("source_order_id"),
                entry_type=str(data["entry_type"]),
                points_delta=int(data["points_delta"]),
                occurred_at=data["occurred_at"],
                source_system=source_system,
                source_record_id=source_id,
                sync_run_id=sync_run_id,
                mapping_version=mapping_version,
                schema_version=CANONICAL_SCHEMA_VERSION,
                source_updated_at=data["occurred_at"],
                ingested_at=now,
                raw_payload=_json_safe(raw_payload),
            )
            self.session.add(obj)
            self.session.flush()
            return obj

        existing.points_delta = int(data["points_delta"])
        existing.sync_run_id = sync_run_id
        existing.ingested_at = now
        self.session.flush()
        return existing

    def get_domain_counts(self, tenant_id: uuid.UUID) -> dict[str, int]:
        models: dict[str, Any] = {
            "products": Product,
            "product_variants": ProductVariant,
            "inventory": InventoryPosition,
            "prices": Price,
            "promotions": Promotion,
            "coupons": Coupon,
            "orders": Order,
            "returns": ReturnRecord,
            "refunds": Refund,
            "loyalty_accounts": LoyaltyAccount,
            "loyalty_entries": LoyaltyEntry,
        }
        return {
            name: int(
                self.session.scalar(
                    select(func.count(model.id)).where(model.tenant_id == tenant_id)
                )
                or 0
            )
            for name, model in models.items()
        }

    def list_sample_skus(self, tenant_id: uuid.UUID, limit: int = 10) -> list[str]:
        stmt = (
            select(ProductVariant.sku)
            .where(ProductVariant.tenant_id == tenant_id)
            .order_by(ProductVariant.sku.asc())
            .limit(limit)
        )
        return list(self.session.scalars(stmt).all())


class SnapshotRepository:
    """Tenant-scoped persistence for immutable DigitalTwinSnapshots."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_tenant(self, tenant_id: uuid.UUID) -> list[DigitalTwinSnapshot]:
        stmt = (
            select(DigitalTwinSnapshot)
            .where(DigitalTwinSnapshot.tenant_id == tenant_id)
            .order_by(DigitalTwinSnapshot.created_at.desc())
        )
        return list(self.session.scalars(stmt).all())

    def get_by_id(
        self, tenant_id: uuid.UUID, snapshot_id: uuid.UUID
    ) -> DigitalTwinSnapshot | None:
        stmt = select(DigitalTwinSnapshot).where(
            DigitalTwinSnapshot.tenant_id == tenant_id,
            DigitalTwinSnapshot.id == snapshot_id,
        )
        return self.session.scalar(stmt)

    def create(
        self,
        tenant_id: uuid.UUID,
        name: str,
        status: str,
        content_hash: str,
        included_sync_run_ids: list[str],
        source_cutoff_at: datetime | None,
        temporal_warnings: list[dict[str, Any]],
        data_quality_summary: dict[str, Any],
        domain_counts: dict[str, int],
        currency_assumptions: str,
        timezone_assumptions: str,
        created_by_user_id: uuid.UUID | None,
    ) -> DigitalTwinSnapshot:
        snapshot = DigitalTwinSnapshot(
            tenant_id=tenant_id,
            name=name.strip(),
            status=status,
            canonical_schema_version=CANONICAL_SCHEMA_VERSION,
            content_hash=content_hash,
            included_sync_run_ids=included_sync_run_ids,
            source_cutoff_at=source_cutoff_at,
            temporal_warnings=temporal_warnings,
            data_quality_summary=data_quality_summary,
            domain_counts=domain_counts,
            currency_assumptions=currency_assumptions,
            timezone_assumptions=timezone_assumptions,
            created_by_user_id=created_by_user_id,
        )
        self.session.add(snapshot)
        self.session.flush()
        return snapshot
