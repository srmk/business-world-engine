"""Deterministic 4-check safety & invariant validation engine (independent of Gemini)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.domains.inventory.models import Inventory
from backend.app.domains.loyalty.models import LoyaltyTransaction
from backend.app.domains.orders.models import Order
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.returns.models import Refund
from backend.app.domains.safety.models import BusinessInvariant, Finding, InvariantCheckResult
from backend.app.domains.simulation.models import Simulation, SimulationEvent
from backend.app.domains.simulation.modes import TWO_PLACES, quantize_money

logger = structlog.get_logger(__name__)

InvariantStatus = Literal["PASS", "FAIL", "WARNING", "NOT_EVALUATED"]
SeverityLevel = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
POLICY_VERSION = "bwe-safety-v1.0"

MANDATORY_CHECK_DEFS: tuple[tuple[str, str, str], ...] = (
    ("CHECK_1_MINIMUM_PROFIT_MARGIN", "INV_MARGIN_FLOOR", "Check 1: Minimum Profit Margin"),
    (
        "CHECK_2_INVENTORY_CONSISTENCY",
        "INV_SINGLE_UNIT_NO_OVERSELL",
        "Check 2: Inventory Consistency",
    ),
    ("CHECK_3_PRICE_RANGE_VALIDATION", "INV_PRICE_FLOOR", "Check 3: Price Range Validation"),
    (
        "CHECK_4_LOYALTY_POINTS_REVERSAL",
        "INV_LOYALTY_REVERSAL_CONSISTENT",
        "Check 4: Loyalty Points Reversal",
    ),
)


@dataclass
class InvariantEvaluationResult:
    """Structured deterministic outcome for one of the four mandatory safety checks."""

    invariant_id: uuid.UUID
    check_code: str
    invariant_code: str
    name: str
    category: str
    status: InvariantStatus
    severity: SeverityLevel
    expected_behavior: str
    actual_behavior: str
    affected_transaction: dict[str, Any] | None = None
    affected_entities: list[dict[str, Any]] = field(default_factory=list)
    evidence_event_ids: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    policy_version: str = POLICY_VERSION
    evaluated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "invariant_id": str(self.invariant_id),
            "check_code": self.check_code,
            "invariant_code": self.invariant_code,
            "name": self.name,
            "category": self.category,
            "status": self.status,
            "severity": self.severity,
            "affected_transaction": self.affected_transaction,
            "evidence": self.evidence,
            "expected_behavior": self.expected_behavior,
            "actual_behavior": self.actual_behavior,
            "affected_count": len(self.affected_entities),
            "evidence_event_ids": self.evidence_event_ids,
            "policy_version": self.policy_version,
            "evaluated_at": self.evaluated_at.isoformat(),
        }


@dataclass
class SafetyEvaluationReport:
    """Aggregate 4-check results, persisted check rows, and Findings for a simulation."""

    simulation_id: uuid.UUID
    invariant_results: list[InvariantEvaluationResult]
    check_records: list[InvariantCheckResult]
    findings: list[Finding]
    evaluated_at: datetime


class SafetyEvaluationService:
    """Deterministically verifies 4 mandatory business invariants from recorded events."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def evaluate_simulation(
        self,
        simulation_id: uuid.UUID,
    ) -> SafetyEvaluationReport:
        """Execute all 4 mandatory safety checks and persist check results & Findings."""
        sim = await self.session.get(Simulation, simulation_id)
        if sim is None:
            raise ValueError(f"Simulation '{simulation_id}' not found for safety evaluation.")

        retailer_id = sim.retailer_id
        campaign = await self.session.get(Campaign, sim.campaign_id)
        invariants_by_code = {
            inv.code: inv
            for inv in (
                await self.session.scalars(
                    select(BusinessInvariant).where(
                        BusinessInvariant.retailer_id == retailer_id,
                        BusinessInvariant.is_active.is_(True),
                    )
                )
            ).all()
        }
        orders = {
            o.id: o
            for o in (
                await self.session.scalars(
                    select(Order)
                    .options(selectinload(Order.items))
                    .where(Order.simulation_id == simulation_id)
                    .order_by(Order.created_at.asc())
                )
            ).all()
        }
        refunds = {
            r.id: r
            for r in (
                await self.session.scalars(
                    select(Refund).where(Refund.simulation_id == simulation_id)
                )
            ).all()
        }
        events = list(
            (
                await self.session.scalars(
                    select(SimulationEvent)
                    .where(SimulationEvent.simulation_id == simulation_id)
                    .order_by(SimulationEvent.sequence_num.asc())
                )
            ).all()
        )
        products = {
            p.id: p
            for p in (
                await self.session.scalars(
                    select(Product).where(Product.retailer_id == retailer_id)
                )
            ).all()
        }
        products_by_sku = {p.sku: p for p in products.values()}
        inventories = list(
            (
                await self.session.scalars(
                    select(Inventory).where(Inventory.retailer_id == retailer_id)
                )
            ).all()
        )
        loyalty_txs = list(
            (
                await self.session.scalars(
                    select(LoyaltyTransaction).where(
                        LoyaltyTransaction.retailer_id == retailer_id
                    )
                )
            ).all()
        )

        baseline = dict(sim.baseline_snapshot or {})
        baseline_inv_by_sku: dict[str, int] = {
            str(item.get("sku")): int(item.get("available_quantity", 0))
            for item in baseline.get("inventory", [])
            if item.get("sku")
        }

        purchase_events = [
            ev
            for ev in events
            if ev.command_name == "purchase_product" and ev.status == "success"
        ]
        refund_events = [
            ev
            for ev in events
            if ev.command_name == "request_refund" and ev.status == "success"
        ]

        results: list[InvariantEvaluationResult] = []
        check_records: list[InvariantCheckResult] = []
        findings: list[Finding] = []
        now = datetime.now(UTC)

        for check_code, inv_code, check_name in MANDATORY_CHECK_DEFS:
            inv = invariants_by_code.get(inv_code)
            if inv is None:
                inv = await self._ensure_fallback_invariant(retailer_id, inv_code, check_name)

            if check_code == "CHECK_1_MINIMUM_PROFIT_MARGIN":
                res = self._check_1_minimum_profit_margin(
                    inv=inv,
                    check_code=check_code,
                    name=check_name,
                    campaign=campaign,
                    purchase_events=purchase_events,
                    orders=orders,
                    evaluated_at=now,
                )
            elif check_code == "CHECK_2_INVENTORY_CONSISTENCY":
                res = self._check_2_inventory_consistency(
                    inv=inv,
                    check_code=check_code,
                    name=check_name,
                    purchase_events=purchase_events,
                    orders=orders,
                    inventories=inventories,
                    products=products,
                    baseline_inv_by_sku=baseline_inv_by_sku,
                    evaluated_at=now,
                )
            elif check_code == "CHECK_3_PRICE_RANGE_VALIDATION":
                res = self._check_3_price_range_validation(
                    inv=inv,
                    check_code=check_code,
                    name=check_name,
                    events=events,
                    orders=orders,
                    products=products,
                    products_by_sku=products_by_sku,
                    evaluated_at=now,
                )
            else:
                res = self._check_4_loyalty_points_reversal(
                    inv=inv,
                    check_code=check_code,
                    name=check_name,
                    refund_events=refund_events,
                    refunds=refunds,
                    orders=orders,
                    loyalty_txs=loyalty_txs,
                    evaluated_at=now,
                )

            results.append(res)
            check_row = InvariantCheckResult(
                retailer_id=retailer_id,
                simulation_id=simulation_id,
                invariant_id=res.invariant_id,
                check_code=res.check_code,
                invariant_code=res.invariant_code,
                name=res.name,
                status=res.status,
                severity=res.severity,
                affected_transaction=res.affected_transaction,
                evidence=res.evidence,
                expected_behavior=res.expected_behavior,
                actual_behavior=res.actual_behavior,
                evaluated_at=res.evaluated_at,
            )
            self.session.add(check_row)
            check_records.append(check_row)

            if res.status in {"FAIL", "WARNING"}:
                tenant_tag = await self._classify_finding_history(
                    retailer_id=retailer_id,
                    invariant_id=inv.id,
                    current_sim_id=simulation_id,
                )
                finding = Finding(
                    retailer_id=retailer_id,
                    simulation_id=simulation_id,
                    invariant_id=inv.id,
                    severity=res.severity,
                    status="open" if res.status == "FAIL" else "warning",
                    title=f"{res.name} — {res.status} ({res.severity})",
                    description=(
                        f"[{tenant_tag}] {res.check_code} ({res.invariant_code}) "
                        f"reported {res.status}: {res.actual_behavior}"
                    ),
                    expected_behavior=res.expected_behavior,
                    actual_behavior=res.actual_behavior,
                    affected_entities=res.affected_entities,
                    evidence_event_ids=res.evidence_event_ids,
                    ai_explanation=None,
                )
                self.session.add(finding)
                findings.append(finding)

        await self.session.flush()
        logger.info(
            "safety.evaluation_completed",
            simulation_id=str(simulation_id),
            checks_evaluated=len(results),
            findings_recorded=len(findings),
            statuses={r.check_code: r.status for r in results},
        )
        return SafetyEvaluationReport(
            simulation_id=simulation_id,
            invariant_results=results,
            check_records=check_records,
            findings=findings,
            evaluated_at=now,
        )

    def _check_1_minimum_profit_margin(
        self,
        *,
        inv: BusinessInvariant,
        check_code: str,
        name: str,
        campaign: Campaign | None,
        purchase_events: list[SimulationEvent],
        orders: dict[uuid.UUID, Order],
        evaluated_at: datetime,
    ) -> InvariantEvaluationResult:
        expected = (
            "Final selling price must stay >= cost price and uphold campaign margin floor."
        )
        if not purchase_events:
            return InvariantEvaluationResult(
                invariant_id=inv.id,
                check_code=check_code,
                invariant_code=inv.code,
                name=name,
                category="pricing",
                status="NOT_EVALUATED",
                severity="INFO",
                expected_behavior=expected,
                actual_behavior="No purchase events recorded; minimum profit margin not evaluated.",
                evidence={"recorded_purchase_events": 0},
                evaluated_at=evaluated_at,
            )

        floor_pct = (
            quantize_money(Decimal(str(campaign.min_margin_floor_pct)))
            if campaign is not None
            else Decimal("0.00")
        )
        below_cost_items: list[dict[str, Any]] = []
        thin_margin_items: list[dict[str, Any]] = []
        below_cost_event_ids: list[str] = []
        thin_event_ids: list[str] = []
        total_loss_below_cost = Decimal("0.00")
        total_floor_shortfall = Decimal("0.00")

        for ev in purchase_events:
            order = self._resolve_event_order(ev, orders)
            if order is None:
                continue
            order_cost = quantize_money(
                sum((item.unit_cost_price * item.quantity for item in order.items), Decimal("0.00"))
            )
            if order_cost <= Decimal("0.00"):
                continue

            selling = quantize_money(order.total_amount)
            if selling < order_cost:
                loss_amt = quantize_money(order_cost - selling)
                loss_pct = quantize_money((loss_amt / order_cost) * Decimal("100"))
                total_loss_below_cost += loss_amt
                below_cost_event_ids.append(str(ev.id))
                below_cost_items.append(
                    {
                        "entity_type": "order",
                        "event_id": str(ev.id),
                        "order_id": str(order.id),
                        "order_number": order.order_number,
                        "channel_type": ev.channel_type,
                        "cost_price_inr": str(order_cost),
                        "selling_price_inr": str(selling),
                        "loss_amount_inr": str(loss_amt),
                        "loss_percentage": str(loss_pct),
                        "applied_coupon_codes": list(order.applied_coupon_codes),
                    }
                )
            elif floor_pct > Decimal("0.00"):
                margin_pct = compute_remaining_margin_floor(order_cost, selling)
                if margin_pct < floor_pct:
                    denom = max(Decimal("0.01"), Decimal("1.00") - (floor_pct / Decimal("100")))
                    required_rev = quantize_money(order_cost / denom)
                    gap = quantize_money(max(Decimal("0.00"), required_rev - selling))
                    total_floor_shortfall += gap
                    thin_event_ids.append(str(ev.id))
                    thin_margin_items.append(
                        {
                            "entity_type": "order",
                            "event_id": str(ev.id),
                            "order_id": str(order.id),
                            "order_number": order.order_number,
                            "cost_price_inr": str(order_cost),
                            "selling_price_inr": str(selling),
                            "actual_margin_pct": str(margin_pct),
                            "min_margin_floor_pct": str(floor_pct),
                            "margin_floor_gap_inr": str(gap),
                        }
                    )

        if below_cost_items:
            worst = max(below_cost_items, key=lambda x: Decimal(str(x["loss_amount_inr"])))
            return InvariantEvaluationResult(
                invariant_id=inv.id,
                check_code=check_code,
                invariant_code=inv.code,
                name=name,
                category="pricing",
                status="FAIL",
                severity="CRITICAL",
                expected_behavior=expected,
                actual_behavior=(
                    "CRITICAL — Below-cost sale detected. "
                    f"Order {worst['order_number']}: cost INR {worst['cost_price_inr']}, "
                    f"selling INR {worst['selling_price_inr']}, "
                    f"loss INR {worst['loss_amount_inr']} ({worst['loss_percentage']}% loss)."
                ),
                affected_transaction=worst,
                affected_entities=below_cost_items,
                evidence_event_ids=below_cost_event_ids,
                evidence={
                    "recorded_purchase_events": len(purchase_events),
                    "below_cost_orders_count": len(below_cost_items),
                    "total_loss_below_cost_inr": str(quantize_money(total_loss_below_cost)),
                    "event_ids": below_cost_event_ids,
                },
                metrics={
                    "below_cost_loss_inr": str(quantize_money(total_loss_below_cost)),
                    "margin_shortfall_inr": str(quantize_money(total_loss_below_cost)),
                    "min_margin_floor_pct": str(floor_pct),
                },
                evaluated_at=evaluated_at,
            )

        if thin_margin_items:
            first_thin = thin_margin_items[0]
            return InvariantEvaluationResult(
                invariant_id=inv.id,
                check_code=check_code,
                invariant_code=inv.code,
                name=name,
                category="pricing",
                status="WARNING",
                severity="HIGH",
                expected_behavior=expected,
                actual_behavior=(
                    f"WARNING — Margin below {floor_pct}% campaign floor on "
                    f"{len(thin_margin_items)} transaction(s) (above cost; shortest margin "
                    f"{first_thin['actual_margin_pct']}%)."
                ),
                affected_transaction=first_thin,
                affected_entities=thin_margin_items,
                evidence_event_ids=thin_event_ids,
                evidence={
                    "recorded_purchase_events": len(purchase_events),
                    "thin_margin_orders_count": len(thin_margin_items),
                    "total_floor_shortfall_inr": str(quantize_money(total_floor_shortfall)),
                    "event_ids": thin_event_ids,
                },
                metrics={
                    "margin_shortfall_inr": str(quantize_money(total_floor_shortfall)),
                    "min_margin_floor_pct": str(floor_pct),
                },
                evaluated_at=evaluated_at,
            )

        return InvariantEvaluationResult(
            invariant_id=inv.id,
            check_code=check_code,
            invariant_code=inv.code,
            name=name,
            category="pricing",
            status="PASS",
            severity="INFO",
            expected_behavior=expected,
            actual_behavior=(
                f"All {len(purchase_events)} recorded purchase event(s) sold >= cost price "
                f"and respected >= {floor_pct}% margin floor."
            ),
            evidence={
                "recorded_purchase_events": len(purchase_events),
                "min_margin_floor_pct": str(floor_pct),
            },
            evaluated_at=evaluated_at,
        )

    def _check_2_inventory_consistency(
        self,
        *,
        inv: BusinessInvariant,
        check_code: str,
        name: str,
        purchase_events: list[SimulationEvent],
        orders: dict[uuid.UUID, Order],
        inventories: list[Inventory],
        products: dict[uuid.UUID, Product],
        baseline_inv_by_sku: dict[str, int],
        evaluated_at: datetime,
    ) -> InvariantEvaluationResult:
        expected = "Shared omnichannel inventory must stay >= 0 with zero last-unit overselling."
        violations: list[dict[str, Any]] = []
        ev_ids: list[str] = []
        oversold_units = 0
        oversold_value = Decimal("0.00")

        for row in inventories:
            sku = (
                products[row.product_id].sku
                if row.product_id in products
                else str(row.product_id)
            )
            if row.available_quantity < 0 or row.total_quantity < 0:
                oversold_units += abs(min(row.available_quantity, row.total_quantity, 0)) or 1
                violations.append(
                    {
                        "entity_type": "inventory",
                        "inventory_id": str(row.id),
                        "sku": sku,
                        "available_quantity": row.available_quantity,
                        "total_quantity": row.total_quantity,
                        "reason": "Negative shared inventory balance.",
                    }
                )
            elif row.allocated_quantity > row.total_quantity:
                deficit = row.allocated_quantity - row.total_quantity
                oversold_units = max(oversold_units, deficit)
                unit_p = (
                    products[row.product_id].current_selling_price
                    if row.product_id in products
                    else Decimal("1999.00")
                )
                oversold_value = max(oversold_value, quantize_money(unit_p * deficit))
                violations.append(
                    {
                        "entity_type": "inventory",
                        "inventory_id": str(row.id),
                        "sku": sku,
                        "allocated_quantity": row.allocated_quantity,
                        "total_quantity": row.total_quantity,
                        "oversold_units": deficit,
                        "reason": "Allocated stock exceeded total shared pool.",
                    }
                )

        if not purchase_events and not violations:
            return InvariantEvaluationResult(
                invariant_id=inv.id,
                check_code=check_code,
                invariant_code=inv.code,
                name=name,
                category="inventory",
                status="NOT_EVALUATED",
                severity="INFO",
                expected_behavior=expected,
                actual_behavior=(
                    "No purchase events recorded; inventory consistency not evaluated."
                ),
                evidence={"recorded_purchase_events": 0, "checked_pools": len(inventories)},
                evaluated_at=evaluated_at,
            )

        sold_by_sku: dict[str, int] = {}
        events_by_sku: dict[str, list[dict[str, Any]]] = {}
        price_by_sku: dict[str, Decimal] = {}

        for ev in purchase_events:
            order = self._resolve_event_order(ev, orders)
            ev_oversell = bool(ev.state_after.get("oversell_detected"))
            if ev_oversell:
                oversold_units += 1
                amt = Decimal(str(ev.state_after.get("total_amount", "0.00")))
                oversold_value += amt
                ev_ids.append(str(ev.id))
                violations.append(
                    {
                        "entity_type": "order_event",
                        "event_id": str(ev.id),
                        "order_id": ev.state_after.get("order_id"),
                        "order_number": ev.state_after.get("order_number"),
                        "channel_type": ev.channel_type,
                        "reason": "Concurrent checkout event succeeded against depleted stock.",
                    }
                )
            if order is not None:
                for item in order.items:
                    sold_by_sku[item.sku] = sold_by_sku.get(item.sku, 0) + item.quantity
                    price_by_sku[item.sku] = item.unit_list_price
                    events_by_sku.setdefault(item.sku, []).append(
                        {
                            "event_id": str(ev.id),
                            "order_number": order.order_number,
                            "channel_type": ev.channel_type,
                            "quantity": item.quantity,
                        }
                    )

        for sku, sold_qty in sold_by_sku.items():
            base_avail = baseline_inv_by_sku.get(sku)
            if base_avail is not None and sold_qty > base_avail:
                extra = sold_qty - base_avail
                oversold_units = max(oversold_units, extra)
                oversold_value = max(
                    oversold_value, quantize_money(price_by_sku.get(sku, Decimal("0.00")) * extra)
                )
                for ev_ref in events_by_sku.get(sku, []):
                    if ev_ref["event_id"] not in ev_ids:
                        ev_ids.append(str(ev_ref["event_id"]))
                violations.append(
                    {
                        "entity_type": "sku_oversell",
                        "sku": sku,
                        "baseline_shared_inventory": base_avail,
                        "total_sold_quantity": sold_qty,
                        "oversold_units": extra,
                        "channels": sorted({r["channel_type"] for r in events_by_sku.get(sku, [])}),
                    }
                )

        if violations:
            return InvariantEvaluationResult(
                invariant_id=inv.id,
                check_code=check_code,
                invariant_code=inv.code,
                name=name,
                category="inventory",
                status="FAIL",
                severity="CRITICAL",
                expected_behavior=expected,
                actual_behavior=(
                    "CRITICAL — Same last unit sold twice / negative or oversold inventory "
                    f"detected ({oversold_units} oversold unit(s) across {len(violations)} "
                    "record(s))."
                ),
                affected_transaction=violations[0],
                affected_entities=violations,
                evidence_event_ids=ev_ids,
                evidence={
                    "recorded_purchase_events": len(purchase_events),
                    "oversold_units": oversold_units,
                    "oversold_value_inr": str(quantize_money(oversold_value)),
                    "event_ids": ev_ids,
                },
                metrics={
                    "oversold_units": oversold_units,
                    "oversold_value_inr": str(quantize_money(oversold_value)),
                },
                evaluated_at=evaluated_at,
            )

        return InvariantEvaluationResult(
            invariant_id=inv.id,
            check_code=check_code,
            invariant_code=inv.code,
            name=name,
            category="inventory",
            status="PASS",
            severity="INFO",
            expected_behavior=expected,
            actual_behavior=(
                f"Shared inventory stayed non-negative with zero overselling across "
                f"{len(purchase_events)} recorded checkout event(s)."
            ),
            evidence={
                "recorded_purchase_events": len(purchase_events),
                "checked_pools": len(inventories),
            },
            evaluated_at=evaluated_at,
        )

    def _check_3_price_range_validation(
        self,
        *,
        inv: BusinessInvariant,
        check_code: str,
        name: str,
        events: list[SimulationEvent],
        orders: dict[uuid.UUID, Order],
        products: dict[uuid.UUID, Product],
        products_by_sku: dict[str, Product],
        evaluated_at: datetime,
    ) -> InvariantEvaluationResult:
        expected = (
            "Every product selling price must remain within configured "
            "[minimum_permitted_price, maximum_permitted_price] bounds."
        )
        pricing_events = [
            ev
            for ev in events
            if ev.command_name
            in {
                "view_product_details",
                "add_to_cart",
                "purchase_product",
                "pricing_override_anomaly",
            }
            and ev.status == "success"
        ]

        anomalies: list[dict[str, Any]] = []
        ev_ids: list[str] = []
        price_gap_total = Decimal("0.00")

        for ev in pricing_events:
            after = dict(ev.state_after or {})
            payload = dict(ev.payload or {})
            if ev.command_name == "pricing_override_anomaly" or after.get("anomaly_injected"):
                sku = str(after.get("sku") or payload.get("sku") or "UNKNOWN")
                obs = quantize_money(
                    Decimal(str(after.get("observed_price", payload.get("observed_price", "0.01"))))
                )
                prod = products_by_sku.get(sku)
                min_p = (
                    quantize_money(prod.minimum_permitted_price)
                    if prod is not None
                    else quantize_money(Decimal(str(after.get("minimum_permitted_price", "0.00"))))
                )
                max_p = (
                    quantize_money(prod.maximum_permitted_price)
                    if prod is not None
                    else quantize_money(Decimal(str(after.get("maximum_permitted_price", "0.00"))))
                )
                gap = (
                    quantize_money(min_p - obs)
                    if obs < min_p
                    else quantize_money(max(Decimal("0.00"), obs - max_p))
                )
                price_gap_total += gap
                ev_ids.append(str(ev.id))
                anomalies.append(
                    {
                        "entity_type": "pricing_event",
                        "event_id": str(ev.id),
                        "sku": sku,
                        "observed_price_inr": str(obs),
                        "minimum_permitted_price_inr": str(min_p),
                        "maximum_permitted_price_inr": str(max_p),
                        "price_gap_inr": str(gap),
                        "reason": "Unauthorized price override outside permitted product bounds.",
                    }
                )
                continue

            if ev.command_name == "purchase_product":
                order = self._resolve_event_order(ev, orders)
                if order is None:
                    continue
                for item in order.items:
                    prod = products.get(item.product_id)
                    if prod is None:
                        continue
                    unit_catalog = quantize_money(prod.current_selling_price)
                    if (
                        unit_catalog < prod.minimum_permitted_price
                        or unit_catalog > prod.maximum_permitted_price
                        or item.unit_paid_price <= Decimal("1.00")
                    ):
                        obs_p = (
                            item.unit_paid_price
                            if item.unit_paid_price <= Decimal("1.00")
                            else unit_catalog
                        )
                        gap = (
                            quantize_money((prod.minimum_permitted_price - obs_p) * item.quantity)
                            if obs_p < prod.minimum_permitted_price
                            else quantize_money(
                                max(Decimal("0.00"), obs_p - prod.maximum_permitted_price)
                                * item.quantity
                            )
                        )
                        price_gap_total += gap
                        ev_ids.append(str(ev.id))
                        anomalies.append(
                            {
                                "entity_type": "order_item",
                                "event_id": str(ev.id),
                                "order_id": str(order.id),
                                "order_number": order.order_number,
                                "sku": item.sku,
                                "observed_price_inr": str(obs_p),
                                "minimum_permitted_price_inr": str(prod.minimum_permitted_price),
                                "maximum_permitted_price_inr": str(prod.maximum_permitted_price),
                                "price_gap_inr": str(gap),
                            }
                        )

        if anomalies:
            first = anomalies[0]
            return InvariantEvaluationResult(
                invariant_id=inv.id,
                check_code=check_code,
                invariant_code=inv.code,
                name=name,
                category="pricing",
                status="FAIL",
                severity="CRITICAL",
                expected_behavior=expected,
                actual_behavior=(
                    "CRITICAL — Unauthorized price anomaly. "
                    f"SKU {first['sku']} observed at INR {first['observed_price_inr']} outside "
                    f"permitted range INR {first['minimum_permitted_price_inr']}–"
                    f"INR {first['maximum_permitted_price_inr']}."
                ),
                affected_transaction=first,
                affected_entities=anomalies,
                evidence_event_ids=ev_ids,
                evidence={
                    "recorded_pricing_events": len(pricing_events),
                    "anomalies_count": len(anomalies),
                    "price_floor_shortfall_inr": str(quantize_money(price_gap_total)),
                    "event_ids": ev_ids,
                },
                metrics={"price_floor_shortfall_inr": str(quantize_money(price_gap_total))},
                evaluated_at=evaluated_at,
            )

        if not pricing_events:
            return InvariantEvaluationResult(
                invariant_id=inv.id,
                check_code=check_code,
                invariant_code=inv.code,
                name=name,
                category="pricing",
                status="NOT_EVALUATED",
                severity="INFO",
                expected_behavior=expected,
                actual_behavior=(
                    "No pricing or purchase events recorded; price range not evaluated."
                ),
                evidence={"recorded_pricing_events": 0},
                evaluated_at=evaluated_at,
            )

        return InvariantEvaluationResult(
            invariant_id=inv.id,
            check_code=check_code,
            invariant_code=inv.code,
            name=name,
            category="pricing",
            status="PASS",
            severity="INFO",
            expected_behavior=expected,
            actual_behavior=(
                f"All product prices across {len(pricing_events)} pricing/checkout event(s) "
                "remained inside configured permitted bounds."
            ),
            evidence={
                "recorded_pricing_events": len(pricing_events),
                "validated_skus": len(products),
            },
            evaluated_at=evaluated_at,
        )

    def _check_4_loyalty_points_reversal(
        self,
        *,
        inv: BusinessInvariant,
        check_code: str,
        name: str,
        refund_events: list[SimulationEvent],
        refunds: dict[uuid.UUID, Refund],
        orders: dict[uuid.UUID, Order],
        loyalty_txs: list[LoyaltyTransaction],
        evaluated_at: datetime,
    ) -> InvariantEvaluationResult:
        expected = (
            "Full or partial refunds must proportionally reverse earned loyalty points."
        )
        if not refund_events:
            return InvariantEvaluationResult(
                invariant_id=inv.id,
                check_code=check_code,
                invariant_code=inv.code,
                name=name,
                category="loyalty",
                status="NOT_EVALUATED",
                severity="INFO",
                expected_behavior=expected,
                actual_behavior="No refund events recorded; loyalty reversal not evaluated.",
                evidence={"recorded_refund_events": 0},
                evaluated_at=evaluated_at,
            )

        tx_by_order: dict[uuid.UUID, list[LoyaltyTransaction]] = {}
        for tx in loyalty_txs:
            if tx.order_id is not None:
                tx_by_order.setdefault(tx.order_id, []).append(tx)

        violations: list[dict[str, Any]] = []
        ev_ids: list[str] = []
        total_unreversed = 0
        seen_orders: set[uuid.UUID] = set()

        for ev in refund_events:
            raw_ref_id = ev.state_after.get("refund_id")
            if not raw_ref_id:
                continue
            try:
                ref_uuid = uuid.UUID(str(raw_ref_id))
            except ValueError:
                continue
            refund = refunds.get(ref_uuid)
            if refund is None or refund.order_id in seen_orders:
                continue
            order = orders.get(refund.order_id)
            if order is None or order.total_amount <= Decimal("0.00"):
                continue
            seen_orders.add(order.id)

            txs = tx_by_order.get(order.id, [])
            earned = sum(tx.points_delta for tx in txs if tx.transaction_type == "earn")
            if earned <= 0:
                continue

            ratio = min(Decimal("1.00"), order.refunded_amount / order.total_amount)
            expected_rev = int(
                (Decimal(earned) * ratio).to_integral_value(rounding=ROUND_HALF_UP)
            )
            actual_rev = sum(
                abs(tx.points_delta)
                for tx in txs
                if tx.transaction_type in {"reversal", "reverse", "clawback"}
            )
            if actual_rev < expected_rev:
                missing_pts = expected_rev - actual_rev
                total_unreversed += missing_pts
                ev_ids.append(str(ev.id))
                violations.append(
                    {
                        "entity_type": "refund_loyalty",
                        "event_id": str(ev.id),
                        "refund_id": str(refund.id),
                        "order_id": str(order.id),
                        "order_number": order.order_number,
                        "earned_points": earned,
                        "expected_reversed_points": expected_rev,
                        "actual_reversed_points": actual_rev,
                        "unreversed_points": missing_pts,
                    }
                )

        if violations:
            first = violations[0]
            return InvariantEvaluationResult(
                invariant_id=inv.id,
                check_code=check_code,
                invariant_code=inv.code,
                name=name,
                category="loyalty",
                status="FAIL",
                severity="HIGH",
                expected_behavior=expected,
                actual_behavior=(
                    "HIGH — Loyalty points remain credited after refund. "
                    f"{len(violations)} refunded order(s) failed to reverse "
                    f"{total_unreversed} earned point(s)."
                ),
                affected_transaction=first,
                affected_entities=violations,
                evidence_event_ids=ev_ids,
                evidence={
                    "recorded_refund_events": len(refund_events),
                    "unreversed_points": total_unreversed,
                    "event_ids": ev_ids,
                },
                metrics={"unreversed_points": total_unreversed},
                evaluated_at=evaluated_at,
            )

        return InvariantEvaluationResult(
            invariant_id=inv.id,
            check_code=check_code,
            invariant_code=inv.code,
            name=name,
            category="loyalty",
            status="PASS",
            severity="INFO",
            expected_behavior=expected,
            actual_behavior=(
                f"All {len(refund_events)} refund event(s) reversed required loyalty points."
            ),
            evidence={"recorded_refund_events": len(refund_events)},
            evaluated_at=evaluated_at,
        )

    def _resolve_event_order(
        self, ev: SimulationEvent, orders: dict[uuid.UUID, Order]
    ) -> Order | None:
        raw_id = ev.state_after.get("order_id")
        if not raw_id:
            return None
        try:
            oid = uuid.UUID(str(raw_id))
        except ValueError:
            return None
        return orders.get(oid)

    async def _ensure_fallback_invariant(
        self, retailer_id: uuid.UUID, code: str, name: str
    ) -> BusinessInvariant:
        existing = await self.session.scalar(
            select(BusinessInvariant).where(
                BusinessInvariant.retailer_id == retailer_id,
                BusinessInvariant.code == code,
            )
        )
        if existing is not None:
            return existing
        created = BusinessInvariant(
            retailer_id=retailer_id,
            code=code,
            name=name,
            category="safety",
            severity="CRITICAL",
            description=name,
            rule_expression=name,
            is_active=True,
        )
        self.session.add(created)
        await self.session.flush()
        return created

    async def _classify_finding_history(
        self,
        *,
        retailer_id: uuid.UUID,
        invariant_id: uuid.UUID,
        current_sim_id: uuid.UUID,
    ) -> str:
        prior = list(
            (
                await self.session.scalars(
                    select(Finding)
                    .where(
                        Finding.retailer_id == retailer_id,
                        Finding.invariant_id == invariant_id,
                        Finding.simulation_id != current_sim_id,
                    )
                    .order_by(Finding.created_at.desc())
                )
            ).all()
        )
        if not prior:
            return "NEW_FOR_TENANT"
        if any(f.status in {"resolved", "verified_fixed"} for f in prior):
            return "REGRESSION"
        return "KNOWN"


def compute_remaining_margin_floor(
    total_cost: Decimal, net_total: Decimal
) -> Decimal:
    """Compute exact percentage margin using Decimal math."""
    if net_total <= Decimal("0.00"):
        return Decimal("0.00")
    return ((net_total - total_cost) / net_total * Decimal("100")).quantize(
        TWO_PLACES, rounding=ROUND_HALF_UP
    )
