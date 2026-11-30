"""Digital Twin hydration from immutable snapshots, deterministic reset, and state hashing."""

import hashlib
import json
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.app.modules.campaigns.models import CampaignVersion
from backend.app.modules.canonical_data.models import (
    Coupon,
    DigitalTwinSnapshot,
    InventoryPosition,
    LoyaltyAccount,
    Price,
    Product,
    ProductVariant,
    Promotion,
)
from backend.app.modules.configurations.models import BusinessConfigurationVersion
from simulation.digital_twin.models import (
    DigitalTwinWorkspace,
    TwinCart,
    TwinCartLine,
    TwinCoupon,
    TwinCouponRedemption,
    TwinInventoryPosition,
    TwinInventoryReservation,
    TwinLoyaltyAccount,
    TwinLoyaltyEntry,
    TwinOrder,
    TwinOrderLine,
    TwinPrice,
    TwinProduct,
    TwinPromotion,
    TwinRefund,
    TwinReturn,
    TwinTraceEvent,
    TwinVariant,
)


class DigitalTwinLifecycleError(ValueError):
    """Raised when snapshot, configuration, or workspace preconditions fail."""


def _iso_or_none(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt is not None else None


def _parse_dt_or_none(val: str | None) -> datetime | None:
    return datetime.fromisoformat(val) if val else None


class DigitalTwinManager:
    """Hydrates, resets, and hashes isolated Digital Twin workspaces."""

    def create_workspace_from_snapshot(
        self,
        session: Session,
        *,
        tenant_id: uuid.UUID,
        snapshot_id: uuid.UUID,
        business_configuration_version_id: uuid.UUID,
        name: str,
        campaign_version_id: uuid.UUID | None = None,
        seed: int = 42,
        created_by_user_id: uuid.UUID | None = None,
        allow_incomplete_snapshot: bool = False,
    ) -> DigitalTwinWorkspace:
        """Create an isolated Digital Twin from an immutable snapshot and published policy."""
        snapshot = session.scalar(
            select(DigitalTwinSnapshot).where(
                DigitalTwinSnapshot.id == snapshot_id,
                DigitalTwinSnapshot.tenant_id == tenant_id,
            )
        )
        if snapshot is None:
            raise DigitalTwinLifecycleError("Digital Twin snapshot not found.")
        if snapshot.status == "incomplete" and not allow_incomplete_snapshot:
            raise DigitalTwinLifecycleError(
                "Snapshot is incomplete; import products/variants, inventory, and prices first."
            )

        cfg_ver = session.scalar(
            select(BusinessConfigurationVersion).where(
                BusinessConfigurationVersion.id == business_configuration_version_id,
                BusinessConfigurationVersion.tenant_id == tenant_id,
            )
        )
        if cfg_ver is None:
            raise DigitalTwinLifecycleError("Business configuration version not found.")
        if cfg_ver.status not in {"published", "superseded"}:
            raise DigitalTwinLifecycleError(
                "Digital Twin requires an immutable published business configuration version."
            )

        if campaign_version_id is not None:
            camp_ver = session.scalar(
                select(CampaignVersion).where(
                    CampaignVersion.id == campaign_version_id,
                    CampaignVersion.tenant_id == tenant_id,
                )
            )
            if camp_ver is None:
                raise DigitalTwinLifecycleError("Campaign version not found.")
            if camp_ver.status not in {"published", "superseded"}:
                raise DigitalTwinLifecycleError(
                    "Digital Twin requires an immutable published campaign version."
                )

        products = list(
            session.scalars(
                select(Product)
                .where(Product.tenant_id == tenant_id)
                .order_by(Product.sku_code.asc())
            ).all()
        )
        variants = list(
            session.scalars(
                select(ProductVariant)
                .where(ProductVariant.tenant_id == tenant_id)
                .order_by(ProductVariant.sku.asc())
            ).all()
        )
        inventory = list(
            session.scalars(
                select(InventoryPosition)
                .where(InventoryPosition.tenant_id == tenant_id)
                .order_by(InventoryPosition.sku.asc(), InventoryPosition.location_code.asc())
            ).all()
        )
        prices = list(
            session.scalars(
                select(Price)
                .where(Price.tenant_id == tenant_id)
                .order_by(Price.sku.asc(), Price.channel_code.asc(), Price.id.asc())
            ).all()
        )
        promotions = list(
            session.scalars(
                select(Promotion)
                .where(Promotion.tenant_id == tenant_id)
                .order_by(Promotion.code.asc())
            ).all()
        )
        coupons = list(
            session.scalars(
                select(Coupon)
                .where(Coupon.tenant_id == tenant_id)
                .order_by(Coupon.code.asc())
            ).all()
        )
        loyalty_accounts = list(
            session.scalars(
                select(LoyaltyAccount)
                .where(LoyaltyAccount.tenant_id == tenant_id)
                .order_by(LoyaltyAccount.external_customer_ref.asc())
            ).all()
        )

        # Deduplicate prices deterministically by (sku, channel_code) keeping latest
        price_by_key: dict[tuple[str, str], Price] = {}
        for pr in prices:
            price_by_key[(pr.sku, pr.channel_code.upper())] = pr

        baseline_payload: dict[str, Any] = {
            "snapshot_id": str(snapshot.id),
            "snapshot_content_hash": snapshot.content_hash,
            "business_configuration_version_id": str(cfg_ver.id),
            "products": [
                {
                    "sku_code": p.sku_code,
                    "name": p.name,
                    "brand": p.brand,
                    "category": p.category,
                    "status": p.status,
                }
                for p in products
            ],
            "variants": [
                {
                    "sku": v.sku,
                    "title": v.title,
                    "attributes": v.attributes,
                }
                for v in variants
            ],
            "inventory": [
                {
                    "sku": inv.sku,
                    "location_code": inv.location_code.upper(),
                    "on_hand": inv.on_hand,
                    "reserved": inv.reserved,
                    "allocated": inv.allocated,
                    "safety_stock": inv.safety_stock,
                }
                for inv in inventory
            ],
            "prices": [
                {
                    "sku": pr.sku,
                    "channel_code": ch,
                    "currency": pr.currency,
                    "list_price": str(pr.list_price),
                    "sale_price": str(pr.sale_price) if pr.sale_price is not None else None,
                    "cost_basis": str(pr.cost_basis) if pr.cost_basis is not None else None,
                }
                for (_, ch), pr in sorted(price_by_key.items())
            ],
            "promotions": [
                {
                    "code": pm.code.upper(),
                    "name": pm.name,
                    "discount_type": pm.discount_type,
                    "discount_value": str(pm.discount_value),
                    "stackable": pm.stackable,
                    "priority": pm.priority,
                    "starts_at": _iso_or_none(pm.starts_at),
                    "ends_at": _iso_or_none(pm.ends_at),
                }
                for pm in promotions
            ],
            "coupons": [
                {
                    "code": cp.code.upper(),
                    "promotion_code": cp.promotion_code.upper(),
                    "max_uses": cp.max_uses,
                    "per_customer_limit": cp.per_customer_limit,
                    "single_use": cp.single_use,
                    "expires_at": _iso_or_none(cp.expires_at),
                }
                for cp in coupons
            ],
            "loyalty_accounts": [
                {
                    "actor_key": la.external_customer_ref,
                    "points_balance": la.points_balance,
                    "tier": la.tier,
                }
                for la in loyalty_accounts
            ],
        }
        baseline_hash = hashlib.sha256(
            json.dumps(baseline_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        workspace = DigitalTwinWorkspace(
            tenant_id=tenant_id,
            name=name.strip(),
            status="ready",
            snapshot_id=snapshot.id,
            business_configuration_version_id=cfg_ver.id,
            campaign_version_id=campaign_version_id,
            currency=snapshot.currency_assumptions or "USD",
            seed=seed,
            baseline_hash=baseline_hash,
            baseline_payload=baseline_payload,
            created_by_user_id=created_by_user_id,
        )
        session.add(workspace)
        session.flush()

        self._hydrate_static_tables(session, workspace, baseline_payload)
        self._hydrate_mutable_tables(session, workspace, baseline_payload)
        session.flush()
        return workspace

    def _hydrate_static_tables(
        self,
        session: Session,
        workspace: DigitalTwinWorkspace,
        baseline: dict[str, Any],
    ) -> None:
        for p in baseline.get("products", []):
            session.add(
                TwinProduct(
                    twin_id=workspace.id,
                    tenant_id=workspace.tenant_id,
                    sku_code=p["sku_code"],
                    name=p["name"],
                    brand=p.get("brand"),
                    category=p.get("category"),
                    status=p.get("status", "active"),
                )
            )
        for v in baseline.get("variants", []):
            session.add(
                TwinVariant(
                    twin_id=workspace.id,
                    tenant_id=workspace.tenant_id,
                    sku=v["sku"],
                    title=v["title"],
                    attributes=v.get("attributes", {}),
                )
            )
        for pr in baseline.get("prices", []):
            session.add(
                TwinPrice(
                    twin_id=workspace.id,
                    tenant_id=workspace.tenant_id,
                    sku=pr["sku"],
                    channel_code=pr["channel_code"],
                    currency=pr["currency"],
                    list_price=Decimal(pr["list_price"]),
                    sale_price=Decimal(pr["sale_price"]) if pr.get("sale_price") else None,
                    cost_basis=Decimal(pr["cost_basis"]) if pr.get("cost_basis") else None,
                )
            )
        for pm in baseline.get("promotions", []):
            session.add(
                TwinPromotion(
                    twin_id=workspace.id,
                    tenant_id=workspace.tenant_id,
                    code=pm["code"],
                    name=pm["name"],
                    discount_type=pm["discount_type"],
                    discount_value=Decimal(pm["discount_value"]),
                    stackable=bool(pm["stackable"]),
                    priority=int(pm["priority"]),
                    starts_at=_parse_dt_or_none(pm.get("starts_at")),
                    ends_at=_parse_dt_or_none(pm.get("ends_at")),
                )
            )

    def _hydrate_mutable_tables(
        self,
        session: Session,
        workspace: DigitalTwinWorkspace,
        baseline: dict[str, Any],
    ) -> None:
        for inv in baseline.get("inventory", []):
            session.add(
                TwinInventoryPosition(
                    twin_id=workspace.id,
                    tenant_id=workspace.tenant_id,
                    sku=inv["sku"],
                    location_code=inv["location_code"],
                    on_hand=int(inv["on_hand"]),
                    reserved=int(inv["reserved"]),
                    allocated=int(inv["allocated"]),
                    safety_stock=int(inv["safety_stock"]),
                    version=1,
                )
            )
        for cp in baseline.get("coupons", []):
            session.add(
                TwinCoupon(
                    twin_id=workspace.id,
                    tenant_id=workspace.tenant_id,
                    code=cp["code"],
                    promotion_code=cp["promotion_code"],
                    max_uses=cp.get("max_uses"),
                    per_customer_limit=cp.get("per_customer_limit"),
                    single_use=bool(cp["single_use"]),
                    uses_count=0,
                    version=1,
                    expires_at=_parse_dt_or_none(cp.get("expires_at")),
                )
            )
        for la in baseline.get("loyalty_accounts", []):
            session.add(
                TwinLoyaltyAccount(
                    twin_id=workspace.id,
                    tenant_id=workspace.tenant_id,
                    actor_key=la["actor_key"],
                    points_balance=int(la["points_balance"]),
                    tier=la.get("tier"),
                )
            )

    def reset_workspace(
        self,
        session: Session,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
    ) -> DigitalTwinWorkspace:
        """Restore Digital Twin mutable state and traces back to its immutable baseline."""
        workspace = session.scalar(
            select(DigitalTwinWorkspace).where(
                DigitalTwinWorkspace.id == twin_id,
                DigitalTwinWorkspace.tenant_id == tenant_id,
            )
        )
        if workspace is None:
            raise DigitalTwinLifecycleError("Digital Twin workspace not found.")

        for model in (
            TwinTraceEvent,
            TwinLoyaltyEntry,
            TwinRefund,
            TwinReturn,
            TwinOrderLine,
            TwinOrder,
            TwinCartLine,
            TwinCart,
            TwinCouponRedemption,
            TwinInventoryReservation,
            TwinLoyaltyAccount,
            TwinCoupon,
            TwinInventoryPosition,
        ):
            session.execute(
                delete(model).where(
                    model.twin_id == workspace.id,
                    model.tenant_id == tenant_id,
                )
            )
        session.flush()

        self._hydrate_mutable_tables(session, workspace, workspace.baseline_payload)
        workspace.status = "ready"
        session.flush()
        return workspace

    def compute_state_hash(
        self,
        session: Session,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
    ) -> str:
        """Compute deterministic SHA-256 hash of mutable Digital Twin business state."""
        inventory = list(
            session.scalars(
                select(TwinInventoryPosition)
                .where(
                    TwinInventoryPosition.twin_id == twin_id,
                    TwinInventoryPosition.tenant_id == tenant_id,
                )
                .order_by(
                    TwinInventoryPosition.sku.asc(),
                    TwinInventoryPosition.location_code.asc(),
                )
            ).all()
        )
        coupons = list(
            session.scalars(
                select(TwinCoupon)
                .where(TwinCoupon.twin_id == twin_id, TwinCoupon.tenant_id == tenant_id)
                .order_by(TwinCoupon.code.asc())
            ).all()
        )
        orders = list(
            session.scalars(
                select(TwinOrder)
                .where(TwinOrder.twin_id == twin_id, TwinOrder.tenant_id == tenant_id)
                .order_by(
                    TwinOrder.actor_key.asc(),
                    TwinOrder.channel_code.asc(),
                    TwinOrder.created_at.asc(),
                )
            ).all()
        )
        refunds = list(
            session.scalars(
                select(TwinRefund)
                .where(TwinRefund.twin_id == twin_id, TwinRefund.tenant_id == tenant_id)
                .order_by(TwinRefund.actor_key.asc(), TwinRefund.created_at.asc())
            ).all()
        )
        loyalty = list(
            session.scalars(
                select(TwinLoyaltyAccount)
                .where(
                    TwinLoyaltyAccount.twin_id == twin_id,
                    TwinLoyaltyAccount.tenant_id == tenant_id,
                )
                .order_by(TwinLoyaltyAccount.actor_key.asc())
            ).all()
        )
        snapshot_state = {
            "inventory": [
                {
                    "sku": i.sku,
                    "location": i.location_code,
                    "on_hand": i.on_hand,
                    "reserved": i.reserved,
                    "allocated": i.allocated,
                }
                for i in inventory
            ],
            "coupons": [{"code": c.code, "uses_count": c.uses_count} for c in coupons],
            "orders": [
                {
                    "actor_key": o.actor_key,
                    "channel_code": o.channel_code,
                    "total": str(o.total.quantize(Decimal("0.01"))),
                    "refunded_total": str(o.refunded_total.quantize(Decimal("0.01"))),
                    "status": o.status,
                }
                for o in orders
            ],
            "refunds": [
                {
                    "actor_key": r.actor_key,
                    "amount": str(r.amount.quantize(Decimal("0.01"))),
                    "status": r.status,
                }
                for r in refunds
            ],
            "loyalty": [
                {"actor_key": la.actor_key, "points_balance": la.points_balance}
                for la in loyalty
            ],
        }
        return hashlib.sha256(
            json.dumps(snapshot_state, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
