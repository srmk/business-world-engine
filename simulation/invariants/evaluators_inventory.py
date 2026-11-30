"""Inventory non-negativity, oversell, reservation consistency, and idempotency invariants."""

from collections import Counter, defaultdict
from typing import Any

from simulation.invariants.types import AuditContext, InvariantEvaluation, dedupe_str
from simulation.transactions.policy import compute_available_to_sell


def evaluate_stock_non_negative(ctx: AuditContext) -> InvariantEvaluation:
    """INV_STOCK_NON_NEGATIVE: On-hand, reserved, and ATS must never drop below zero."""
    if not ctx.positions:
        return InvariantEvaluation(
            invariant_id="INV_STOCK_NON_NEGATIVE",
            category="inventory",
            title="Inventory non-negative & allocation policy guard",
            status="UNVERIFIED",
            severity="critical",
            expected="All inventory quantities and available-to-sell remain non-negative.",
            actual="No inventory positions present in Digital Twin.",
            policy_version=ctx.policy_version_label,
        )

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for pos in ctx.positions:
        eff = ctx.effective_policy("ONLINE", pos.location_code)
        ats = compute_available_to_sell(pos, eff)
        if pos.on_hand < 0 or pos.reserved < 0 or pos.allocated < 0:
            violations.append(
                {
                    "sku": pos.sku,
                    "location_code": pos.location_code,
                    "on_hand": pos.on_hand,
                    "reserved": pos.reserved,
                    "allocated": pos.allocated,
                    "reason": "negative_physical_or_reserved_stock",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_sku(pos.sku))
        elif not eff.allow_negative_available_to_sell and ats < 0:
            violations.append(
                {
                    "sku": pos.sku,
                    "location_code": pos.location_code,
                    "available_to_sell": ats,
                    "on_hand": pos.on_hand,
                    "reserved": pos.reserved,
                    "safety_stock": pos.safety_stock,
                    "reason": "negative_available_to_sell",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_sku(pos.sku))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_STOCK_NON_NEGATIVE",
            category="inventory",
            title="Inventory non-negative & allocation policy guard",
            status="FAIL",
            severity="critical",
            expected="on_hand >= 0, reserved >= 0, and available_to_sell >= 0 per policy.",
            actual=f"Detected {len(violations)} negative inventory / allocation breach(es).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_STOCK_NON_NEGATIVE",
        category="inventory",
        title="Inventory non-negative & allocation policy guard",
        status="PASS",
        severity="critical",
        expected="on_hand >= 0, reserved >= 0, and available_to_sell >= 0 per policy.",
        actual=f"Verified {len(ctx.positions)} inventory position(s).",
        policy_version=ctx.policy_version_label,
    )


def evaluate_single_unit_no_oversell(ctx: AuditContext) -> InvariantEvaluation:
    """INV_SINGLE_UNIT_NO_OVERSELL: Net committed units must not exceed baseline stock."""
    if not ctx.positions:
        return InvariantEvaluation(
            invariant_id="INV_SINGLE_UNIT_NO_OVERSELL",
            category="inventory",
            title="Shared inventory / last-unit oversell protection",
            status="UNVERIFIED",
            severity="critical",
            expected="Net sold units <= initial sellable on_hand for every SKU and location.",
            actual="No inventory positions present in Digital Twin.",
            policy_version=ctx.policy_version_label,
        )

    baseline_inv: dict[tuple[str, str], int] = {}
    for item in ctx.workspace.baseline_payload.get("inventory", []):
        key = (str(item["sku"]), str(item["location_code"]).upper())
        baseline_inv[key] = int(item["on_hand"])

    sold_by_key: dict[tuple[str, str], int] = defaultdict(int)
    orders_by_key: dict[tuple[str, str], list[str]] = defaultdict(list)
    order_map = {o.id: o for o in ctx.orders}

    for ln in ctx.order_lines:
        ord_obj = order_map.get(ln.order_id)
        if ord_obj is None or ord_obj.status == "cancelled":
            continue
        key = (ln.sku, ord_obj.location_code.upper())
        sold_by_key[key] += ln.quantity
        orders_by_key[key].append(str(ord_obj.id))

    restocked_by_key: dict[tuple[str, str], int] = defaultdict(int)
    if ctx.policy.return_refund.restock_on_return:
        for ret in ctx.returns:
            restocked_by_key[(ret.sku, ret.location_code.upper())] += ret.quantity

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for pos in ctx.positions:
        key = (pos.sku, pos.location_code.upper())
        initial_on_hand = baseline_inv.get(key, pos.on_hand)
        net_sold = sold_by_key.get(key, 0) - restocked_by_key.get(key, 0)
        eff = ctx.effective_policy("ONLINE", pos.location_code)
        if not eff.allow_negative_available_to_sell and net_sold > initial_on_hand:
            violations.append(
                {
                    "sku": pos.sku,
                    "location_code": pos.location_code,
                    "baseline_on_hand": initial_on_hand,
                    "net_sold_units": net_sold,
                    "order_ids": orders_by_key.get(key, []),
                }
            )
            for oid in orders_by_key.get(key, []):
                trace_ids.extend(ctx.trace_ids_for_order(oid))
            trace_ids.extend(ctx.trace_ids_for_sku(pos.sku))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_SINGLE_UNIT_NO_OVERSELL",
            category="inventory",
            title="Shared inventory / last-unit oversell protection",
            status="FAIL",
            severity="critical",
            expected="Total net committed units never exceed available baseline inventory.",
            actual=f"Detected {len(violations)} oversell violation(s) on shared inventory.",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_SINGLE_UNIT_NO_OVERSELL",
        category="inventory",
        title="Shared inventory / last-unit oversell protection",
        status="PASS",
        severity="critical",
        expected="Total net committed units never exceed available baseline inventory.",
        actual=f"Verified zero oversells across {len(ctx.positions)} SKU-location position(s).",
        policy_version=ctx.policy_version_label,
    )


def evaluate_reservation_consistency(ctx: AuditContext) -> InvariantEvaluation:
    """INV_RESERVATION_EXPIRY: Active reservation totals must match position.reserved."""
    if not ctx.positions and not ctx.reservations:
        return InvariantEvaluation(
            invariant_id="INV_RESERVATION_EXPIRY",
            category="inventory",
            title="Inventory reservation & release consistency",
            status="NOT_APPLICABLE",
            severity="high",
            expected="Sum of active reservation quantities equals position.reserved.",
            actual="No inventory positions or reservations present.",
            policy_version=ctx.policy_version_label,
        )

    active_sum: dict[tuple[str, str], int] = defaultdict(int)
    for res in ctx.reservations:
        if res.status == "active":
            active_sum[(res.sku, res.location_code.upper())] += res.quantity

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for pos in ctx.positions:
        key = (pos.sku, pos.location_code.upper())
        expected_reserved = active_sum.get(key, 0)
        if pos.reserved != expected_reserved:
            violations.append(
                {
                    "sku": pos.sku,
                    "location_code": pos.location_code,
                    "position_reserved": pos.reserved,
                    "active_reservations_sum": expected_reserved,
                }
            )
            trace_ids.extend(ctx.trace_ids_for_sku(pos.sku))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_RESERVATION_EXPIRY",
            category="inventory",
            title="Inventory reservation & release consistency",
            status="FAIL",
            severity="high",
            expected="Position reserved count matches active reservation ledger.",
            actual=f"Detected {len(violations)} reservation-ledger mismatch(es).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_RESERVATION_EXPIRY",
        category="inventory",
        title="Inventory reservation & release consistency",
        status="PASS",
        severity="high",
        expected="Position reserved count matches active reservation ledger.",
        actual=f"Verified {len(ctx.reservations)} reservation record(s) against inventory.",
        policy_version=ctx.policy_version_label,
    )


def evaluate_duplicate_cmd_idempotent(ctx: AuditContext) -> InvariantEvaluation:
    """INV_DUPLICATE_CMD_IDEMPOTENT: Duplicate idempotency keys must not execute twice."""
    idemp_traces = [tr for tr in ctx.traces if tr.idempotency_key]
    order_keys = Counter(o.idempotency_key for o in ctx.orders if o.idempotency_key)
    success_trace_keys = Counter(
        (tr.command_name, tr.idempotency_key)
        for tr in idemp_traces
        if tr.result_status == "success"
    )

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for key, cnt in order_keys.items():
        if cnt > 1:
            violations.append({"idempotency_key": key, "duplicate_orders": cnt})
    for (cmd, dup_key), cnt in success_trace_keys.items():
        if cnt > 1:
            violations.append(
                {"command_name": cmd, "idempotency_key": dup_key, "successful_executions": cnt}
            )
            trace_ids.extend(
                [
                    str(tr.id)
                    for tr in idemp_traces
                    if tr.command_name == cmd and tr.idempotency_key == dup_key
                ]
            )

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_DUPLICATE_CMD_IDEMPOTENT",
            category="inventory",
            title="Idempotent command deduplication",
            status="FAIL",
            severity="high",
            expected="Each (command_name, idempotency_key) executes financially at most once.",
            actual=f"Detected {len(violations)} duplicate non-idempotent command execution(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_DUPLICATE_CMD_IDEMPOTENT",
        category="inventory",
        title="Idempotent command deduplication",
        status="PASS",
        severity="high",
        expected="Each (command_name, idempotency_key) executes financially at most once.",
        actual=f"Verified {len(idemp_traces)} idempotent command trace(s).",
        policy_version=ctx.policy_version_label,
    )
