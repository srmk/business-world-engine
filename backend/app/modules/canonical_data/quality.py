"""Deterministic data quality, referential integrity, and temporal consistency evaluator."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.modules.canonical_data.models import (
    Coupon,
    InventoryPosition,
    Price,
    ProductVariant,
    Promotion,
    Refund,
)
from backend.app.modules.canonical_data.repositories import CanonicalDataRepository
from backend.app.modules.canonical_data.schemas import (
    DataQualityReportResponse,
    ReferentialIssueSchema,
    TemporalWarningSchema,
)
from backend.app.modules.integrations.models import IntegrationConnection, IntegrationSyncRun

STALE_INVENTORY_GAP = timedelta(hours=24)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def evaluate_data_quality(
    session: Session,
    tenant_id: uuid.UUID,
    connection_id: uuid.UUID | None = None,
) -> DataQualityReportResponse:
    """Compute separated connection health, freshness, integrity, and temporal warnings."""
    conns_stmt = select(IntegrationConnection).where(
        IntegrationConnection.tenant_id == tenant_id
    )
    if connection_id is not None:
        conns_stmt = conns_stmt.where(IntegrationConnection.id == connection_id)
    connections = list(session.scalars(conns_stmt).all())

    health_summary: dict[str, int] = {}
    for conn in connections:
        health_summary[conn.connection_health] = health_summary.get(conn.connection_health, 0) + 1

    runs_stmt = select(IntegrationSyncRun).where(IntegrationSyncRun.tenant_id == tenant_id)
    if connection_id is not None:
        runs_stmt = runs_stmt.where(IntegrationSyncRun.connection_id == connection_id)
    runs = list(session.scalars(runs_stmt).all())

    total_processed = sum(r.processed_rows for r in runs)
    total_accepted = sum(r.accepted_rows for r in runs)
    total_rejected = sum(r.rejected_rows for r in runs)
    rejection_rate = (
        round((total_rejected / total_processed) * 100, 2) if total_processed > 0 else 0.0
    )
    completeness_pct = (
        round((total_accepted / total_processed) * 100, 2) if total_processed > 0 else 0.0
    )

    completed_times = [
        t
        for r in runs
        if r.accepted_rows > 0 and (t := _as_utc(r.completed_at)) is not None
    ]
    last_sync_at = max(completed_times) if completed_times else None
    freshness_hours: float | None = None
    if last_sync_at is not None:
        freshness_hours = round(
            max(0.0, (datetime.now(UTC) - last_sync_at).total_seconds() / 3600), 2
        )

    repo = CanonicalDataRepository(session)
    domain_counts = repo.get_domain_counts(tenant_id)

    # Referential integrity checks
    issues: list[ReferentialIssueSchema] = []
    known_skus = set(
        session.scalars(
            select(ProductVariant.sku).where(ProductVariant.tenant_id == tenant_id)
        ).all()
    )
    if domain_counts["inventory"] > 0:
        inv_skus = set(
            session.scalars(
                select(InventoryPosition.sku).where(InventoryPosition.tenant_id == tenant_id)
            ).all()
        )
        orphan_inv = len(inv_skus - known_skus)
        if orphan_inv > 0:
            issues.append(
                ReferentialIssueSchema(
                    code="ORPHAN_INVENTORY_SKU",
                    domain="inventory",
                    count=orphan_inv,
                    message=f"{orphan_inv} inventory SKU(s) have no matching product variant.",
                )
            )

    if domain_counts["prices"] > 0:
        price_skus = set(
            session.scalars(
                select(Price.sku).where(Price.tenant_id == tenant_id)
            ).all()
        )
        orphan_prices = len(price_skus - known_skus)
        if orphan_prices > 0:
            issues.append(
                ReferentialIssueSchema(
                    code="ORPHAN_PRICE_SKU",
                    domain="prices",
                    count=orphan_prices,
                    message=f"{orphan_prices} price SKU(s) have no matching product variant.",
                )
            )

    if domain_counts["coupons"] > 0:
        promo_codes = set(
            session.scalars(
                select(Promotion.code).where(Promotion.tenant_id == tenant_id)
            ).all()
        )
        coupon_promos = list(
            session.scalars(
                select(Coupon.promotion_code).where(Coupon.tenant_id == tenant_id)
            ).all()
        )
        missing_promos = sum(1 for pc in coupon_promos if pc not in promo_codes)
        if missing_promos > 0:
            issues.append(
                ReferentialIssueSchema(
                    code="UNLINKED_COUPON_PROMOTION",
                    domain="coupons",
                    count=missing_promos,
                    message=f"{missing_promos} coupon(s) reference an unknown promotion code.",
                )
            )

    if domain_counts["refunds"] > 0:
        unlinked_refunds = int(
            session.scalar(
                select(func.count(Refund.id)).where(
                    Refund.tenant_id == tenant_id, Refund.order_id.is_(None)
                )
            )
            or 0
        )
        if unlinked_refunds > 0:
            issues.append(
                ReferentialIssueSchema(
                    code="UNLINKED_REFUND_ORDER",
                    domain="refunds",
                    count=unlinked_refunds,
                    message=f"{unlinked_refunds} refund(s) do not match a canonical order.",
                )
            )

    # Temporal consistency checks (never silently mix stale inventory with newer prices/promos)
    temporal_warnings: list[TemporalWarningSchema] = []
    inv_max = _as_utc(
        session.scalar(
            select(func.max(InventoryPosition.source_updated_at)).where(
                InventoryPosition.tenant_id == tenant_id
            )
        )
    )
    price_max = _as_utc(
        session.scalar(
            select(func.max(Price.source_updated_at)).where(Price.tenant_id == tenant_id)
        )
    )
    promo_max = _as_utc(
        session.scalar(
            select(func.max(Promotion.source_updated_at)).where(Promotion.tenant_id == tenant_id)
        )
    )

    if (
        inv_max is not None
        and price_max is not None
        and (price_max - inv_max) > STALE_INVENTORY_GAP
    ):
        temporal_warnings.append(
            TemporalWarningSchema(
                code="STALE_INVENTORY_VS_PRICING",
                severity="warning",
                message=(
                    "Inventory source timestamps lag pricing data by more than 24 hours; "
                    "verify inventory freshness before relying on stock simulations."
                ),
                inventory_cutoff_at=inv_max,
                comparison_cutoff_at=price_max,
            )
        )

    if (
        inv_max is not None
        and promo_max is not None
        and (promo_max - inv_max) > STALE_INVENTORY_GAP
    ):
        temporal_warnings.append(
            TemporalWarningSchema(
                code="STALE_INVENTORY_VS_PROMOTIONS",
                severity="warning",
                message=(
                    "Inventory source timestamps lag promotion data by more than 24 hours; "
                    "snapshot marks this temporal mismatch explicitly."
                ),
                inventory_cutoff_at=inv_max,
                comparison_cutoff_at=promo_max,
            )
        )

    return DataQualityReportResponse(
        tenant_id=tenant_id,
        connection_health_summary=health_summary,
        last_successful_sync_at=last_sync_at,
        data_freshness_hours=freshness_hours,
        required_field_completeness_pct=completeness_pct,
        record_rejection_rate_pct=rejection_rate,
        domain_coverage=domain_counts,
        referential_integrity_issues=issues,
        temporal_warnings=temporal_warnings,
    )
