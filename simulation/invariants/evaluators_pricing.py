"""Pricing, discount-limit, margin-floor, and channel-price invariants."""

from decimal import Decimal
from typing import Any

from simulation.invariants.types import AuditContext, InvariantEvaluation, dedupe_str, pct_str
from simulation.transactions.policy import HUNDRED, quantize_money


def evaluate_price_floor(ctx: AuditContext) -> InvariantEvaluation:
    """INV_PRICE_FLOOR: Net selling prices must satisfy configured minimum_selling_price."""
    active_orders = [o for o in ctx.orders if o.status != "cancelled"]
    if not active_orders and not ctx.prices:
        return InvariantEvaluation(
            invariant_id="INV_PRICE_FLOOR",
            category="pricing_margin",
            title="Minimum selling price floor",
            status="NOT_APPLICABLE",
            severity="high",
            expected="Net unit prices >= configured minimum_selling_price",
            actual="No prices or non-cancelled orders present in twin.",
            policy_version=ctx.policy_version_label,
        )

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []
    checked = 0

    for order in active_orders:
        eff = ctx.effective_policy(order.channel_code, order.location_code)
        lines = ctx.lines_for_order(order.id)
        total_units = sum(ln.quantity for ln in lines)
        discount_sum = order.discount_total + order.loyalty_discount_total
        per_unit_disc = (
            discount_sum / Decimal(total_units) if total_units > 0 else Decimal("0.00")
        )
        for ln in lines:
            checked += 1
            net_unit = quantize_money(max(Decimal("0.00"), ln.unit_price - per_unit_disc))
            if net_unit <= Decimal("0.00") and order.subtotal > Decimal("0.00"):
                violations.append(
                    {"order_id": str(order.id), "sku": ln.sku, "net_unit_price": str(net_unit)}
                )
                trace_ids.extend(ctx.trace_ids_for_order(order.id))
            elif (
                eff.minimum_selling_price is not None
                and net_unit < eff.minimum_selling_price
            ):
                violations.append(
                    {
                        "order_id": str(order.id),
                        "sku": ln.sku,
                        "net_unit_price": str(net_unit),
                        "minimum_selling_price": str(eff.minimum_selling_price),
                    }
                )
                trace_ids.extend(ctx.trace_ids_for_order(order.id))

    if checked == 0:
        return InvariantEvaluation(
            invariant_id="INV_PRICE_FLOOR",
            category="pricing_margin",
            title="Minimum selling price floor",
            status="NOT_APPLICABLE",
            severity="high",
            expected="Net unit prices >= configured minimum_selling_price",
            actual="No non-cancelled order lines to evaluate.",
            policy_version=ctx.policy_version_label,
        )

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_PRICE_FLOOR",
            category="pricing_margin",
            title="Minimum selling price floor",
            status="FAIL",
            severity="high",
            expected="All sold items maintain net price >= configured minimum_selling_price.",
            actual=f"Detected {len(violations)} line(s) below minimum selling price floor.",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_PRICE_FLOOR",
        category="pricing_margin",
        title="Minimum selling price floor",
        status="PASS",
        severity="high",
        expected="All sold items maintain net price >= configured minimum_selling_price.",
        actual=f"Verified {checked} sold line item(s) against minimum selling price.",
        policy_version=ctx.policy_version_label,
    )


def evaluate_margin_floor(ctx: AuditContext) -> InvariantEvaluation:
    """INV_MARGIN_FLOOR: Net margin must meet floor when cost_basis exists; else UNVERIFIED."""
    active_orders = [o for o in ctx.orders if o.status != "cancelled"]
    if not active_orders:
        return InvariantEvaluation(
            invariant_id="INV_MARGIN_FLOOR",
            category="pricing_margin",
            title="Net margin floor & below-cost guard",
            status="UNVERIFIED",
            severity="critical",
            expected="Reliable cost_basis and completed orders required for margin verification.",
            actual="No non-cancelled orders executed in twin.",
            policy_version=ctx.policy_version_label,
        )

    missing_cost_entities: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []
    verified_lines = 0

    for order in active_orders:
        eff = ctx.effective_policy(order.channel_code, order.location_code)
        lines = ctx.lines_for_order(order.id)
        total_units = sum(ln.quantity for ln in lines)
        discount_sum = order.discount_total + order.loyalty_discount_total
        per_unit_disc = (
            discount_sum / Decimal(total_units) if total_units > 0 else Decimal("0.00")
        )
        for ln in lines:
            if ln.unit_cost_basis is None:
                missing_cost_entities.append({"order_id": str(order.id), "sku": ln.sku})
                continue
            verified_lines += 1
            net_unit = quantize_money(max(Decimal("0.00"), ln.unit_price - per_unit_disc))
            if not eff.allow_sale_below_cost and net_unit < ln.unit_cost_basis:
                violations.append(
                    {
                        "order_id": str(order.id),
                        "sku": ln.sku,
                        "net_unit_price": str(net_unit),
                        "cost_basis": str(ln.unit_cost_basis),
                        "reason": "below_cost",
                    }
                )
                trace_ids.extend(ctx.trace_ids_for_order(order.id))
                continue
            if net_unit > Decimal("0.00"):
                margin_pct = ((net_unit - ln.unit_cost_basis) / net_unit) * HUNDRED
            else:
                margin_pct = Decimal("-100.00")
            if margin_pct < eff.minimum_net_margin_pct:
                violations.append(
                    {
                        "order_id": str(order.id),
                        "sku": ln.sku,
                        "net_unit_price": str(net_unit),
                        "cost_basis": str(ln.unit_cost_basis),
                        "actual_margin_pct": pct_str(margin_pct),
                        "minimum_net_margin_pct": pct_str(eff.minimum_net_margin_pct),
                    }
                )
                trace_ids.extend(ctx.trace_ids_for_order(order.id))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_MARGIN_FLOOR",
            category="pricing_margin",
            title="Net margin floor & below-cost guard",
            status="FAIL",
            severity="critical",
            expected=(
                f"Net margin >= {pct_str(ctx.policy.margin_thresholds.minimum_net_margin_pct)} "
                "and no unauthorized sale below cost."
            ),
            actual=f"Detected {len(violations)} margin floor / below-cost violation(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    if missing_cost_entities:
        return InvariantEvaluation(
            invariant_id="INV_MARGIN_FLOOR",
            category="pricing_margin",
            title="Net margin floor & below-cost guard",
            status="UNVERIFIED",
            severity="high",
            expected="Cost basis present on sold lines to verify margin deterministically.",
            actual=(
                f"{len(missing_cost_entities)} sold line(s) lacked cost_basis; "
                "margin cannot be computed reliably."
            ),
            policy_version=ctx.policy_version_label,
            entity_references=missing_cost_entities,
        )

    return InvariantEvaluation(
        invariant_id="INV_MARGIN_FLOOR",
        category="pricing_margin",
        title="Net margin floor & below-cost guard",
        status="PASS",
        severity="critical",
        expected="All sold lines satisfy configured net margin floor.",
        actual=f"Verified net margin across {verified_lines} line(s) with reliable cost basis.",
        policy_version=ctx.policy_version_label,
    )


def evaluate_discount_limit(ctx: AuditContext) -> InvariantEvaluation:
    """INV_DISCOUNT_LIMIT: Order and item discounts must not exceed configured caps."""
    active_orders = [o for o in ctx.orders if o.status != "cancelled"]
    if not active_orders:
        return InvariantEvaluation(
            invariant_id="INV_DISCOUNT_LIMIT",
            category="pricing_margin",
            title="Order & item discount limits",
            status="NOT_APPLICABLE",
            severity="high",
            expected="Order discount <= max_order_discount_pct and max_order_discount_amount.",
            actual="No non-cancelled orders executed in twin.",
            policy_version=ctx.policy_version_label,
        )

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for order in active_orders:
        eff = ctx.effective_policy(order.channel_code, order.location_code)
        max_pct_cap = quantize_money(order.subtotal * eff.max_order_discount_pct / HUNDRED)
        if order.discount_total > max_pct_cap:
            violations.append(
                {
                    "order_id": str(order.id),
                    "discount_total": str(quantize_money(order.discount_total)),
                    "max_allowed_pct_amount": str(max_pct_cap),
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(order.id))
        if (
            eff.max_order_discount_amount is not None
            and order.discount_total > eff.max_order_discount_amount
        ):
            violations.append(
                {
                    "order_id": str(order.id),
                    "discount_total": str(quantize_money(order.discount_total)),
                    "max_order_discount_amount": str(eff.max_order_discount_amount),
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(order.id))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_DISCOUNT_LIMIT",
            category="pricing_margin",
            title="Order & item discount limits",
            status="FAIL",
            severity="high",
            expected="All order discounts stay within percentage and absolute caps.",
            actual=f"Detected {len(violations)} discount cap breach(es).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_DISCOUNT_LIMIT",
        category="pricing_margin",
        title="Order & item discount limits",
        status="PASS",
        severity="high",
        expected="All order discounts stay within configured caps.",
        actual=f"Verified {len(active_orders)} order(s) within discount caps.",
        policy_version=ctx.policy_version_label,
    )


def evaluate_channel_price_policy(ctx: AuditContext) -> InvariantEvaluation:
    """INV_CHANNEL_PRICE_POLICY: Detect invalid/suspicious prices or channel floor breaches."""
    if not ctx.prices:
        return InvariantEvaluation(
            invariant_id="INV_CHANNEL_PRICE_POLICY",
            category="pricing_margin",
            title="Channel pricing integrity & suspicious price detection",
            status="UNVERIFIED",
            severity="medium",
            expected="Valid positive prices conforming to channel overrides and change caps.",
            actual="No price records loaded in Digital Twin.",
            policy_version=ctx.policy_version_label,
        )

    violations: list[dict[str, Any]] = []
    max_change_pct = ctx.policy.pricing_cost.max_price_change_pct

    for pr in ctx.prices:
        eff = ctx.effective_policy(pr.channel_code, "DEFAULT")
        eff_price = pr.sale_price if pr.sale_price is not None else pr.list_price
        if pr.list_price <= Decimal("0") or eff_price <= Decimal("0"):
            violations.append(
                {
                    "sku": pr.sku,
                    "channel_code": pr.channel_code,
                    "list_price": str(pr.list_price),
                    "effective_price": str(eff_price),
                    "reason": "non_positive_price",
                }
            )
            continue
        if pr.sale_price is not None and pr.sale_price > pr.list_price:
            violations.append(
                {
                    "sku": pr.sku,
                    "channel_code": pr.channel_code,
                    "list_price": str(pr.list_price),
                    "sale_price": str(pr.sale_price),
                    "reason": "sale_price_exceeds_list_price",
                }
            )
        if eff.minimum_selling_price is not None and eff_price < eff.minimum_selling_price:
            violations.append(
                {
                    "sku": pr.sku,
                    "channel_code": pr.channel_code,
                    "effective_price": str(eff_price),
                    "minimum_selling_price": str(eff.minimum_selling_price),
                    "reason": "below_channel_minimum_price",
                }
            )
        if (
            max_change_pct is not None
            and pr.sale_price is not None
            and pr.list_price > Decimal("0")
        ):
            drop_pct = ((pr.list_price - pr.sale_price) / pr.list_price) * HUNDRED
            if drop_pct > max_change_pct:
                violations.append(
                    {
                        "sku": pr.sku,
                        "channel_code": pr.channel_code,
                        "price_drop_pct": pct_str(drop_pct),
                        "max_price_change_pct": pct_str(max_change_pct),
                        "reason": "suspicious_price_drop",
                    }
                )

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_CHANNEL_PRICE_POLICY",
            category="pricing_margin",
            title="Channel pricing integrity & suspicious price detection",
            status="FAIL",
            severity="high",
            expected="Channel prices must be positive, <= list_price, above floor, within cap.",
            actual=f"Detected {len(violations)} invalid or suspicious channel price(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
        )

    return InvariantEvaluation(
        invariant_id="INV_CHANNEL_PRICE_POLICY",
        category="pricing_margin",
        title="Channel pricing integrity & suspicious price detection",
        status="PASS",
        severity="medium",
        expected="All channel prices satisfy channel policy and price-change limits.",
        actual=f"Verified {len(ctx.prices)} channel price record(s).",
        policy_version=ctx.policy_version_label,
    )
