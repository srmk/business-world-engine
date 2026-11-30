"""Returns, refunds, loyalty reversal, and transaction integrity invariants."""

from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal
from typing import Any

from simulation.invariants.types import AuditContext, InvariantEvaluation, as_utc, dedupe_str
from simulation.transactions.policy import quantize_money


def evaluate_refund_eligible_amount(ctx: AuditContext) -> InvariantEvaluation:
    """INV_REFUND_ELIGIBLE_AMOUNT: Cumulative refunds must not exceed eligible paid order total."""
    if not ctx.orders and not ctx.refunds:
        return InvariantEvaluation(
            invariant_id="INV_REFUND_ELIGIBLE_AMOUNT",
            category="returns_refunds_loyalty",
            title="Eligible refund amount & ledger consistency",
            status="NOT_APPLICABLE",
            severity="critical",
            expected="Cumulative refunds <= paid order total and match order.refunded_total.",
            actual="No orders or refunds present in twin.",
            policy_version=ctx.policy_version_label,
        )

    refunds_by_order: dict[Any, list[Any]] = defaultdict(list)
    for ref in ctx.refunds:
        refunds_by_order[ref.order_id].append(ref)

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for order in ctx.orders:
        eff = ctx.effective_policy(order.channel_code, order.location_code)
        order_refunds = refunds_by_order.get(order.id, [])
        summed = quantize_money(sum((r.amount for r in order_refunds), Decimal("0.00")))
        if summed != quantize_money(order.refunded_total):
            violations.append(
                {
                    "order_id": str(order.id),
                    "order_refunded_total": str(quantize_money(order.refunded_total)),
                    "refund_ledger_sum": str(summed),
                    "reason": "refund_ledger_mismatch",
                }
            )
            for r in order_refunds:
                trace_ids.extend(ctx.trace_ids_for_refund(r.id))
        if not eff.max_refund_exceeds_paid_amount and summed > quantize_money(order.total):
            violations.append(
                {
                    "order_id": str(order.id),
                    "order_total": str(quantize_money(order.total)),
                    "refund_ledger_sum": str(summed),
                    "reason": "refund_exceeds_paid_amount",
                }
            )
            for r in order_refunds:
                trace_ids.extend(ctx.trace_ids_for_refund(r.id))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_REFUND_ELIGIBLE_AMOUNT",
            category="returns_refunds_loyalty",
            title="Eligible refund amount & ledger consistency",
            status="FAIL",
            severity="critical",
            expected="Total refunded amount never exceeds paid order total and matches ledger.",
            actual=f"Detected {len(violations)} excess or inconsistent refund(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_REFUND_ELIGIBLE_AMOUNT",
        category="returns_refunds_loyalty",
        title="Eligible refund amount & ledger consistency",
        status="PASS",
        severity="critical",
        expected="Total refunded amount never exceeds paid order total and matches ledger.",
        actual=f"Verified {len(ctx.refunds)} refund(s) across {len(ctx.orders)} order(s).",
        policy_version=ctx.policy_version_label,
    )


def evaluate_duplicate_refund_idempotent(ctx: AuditContext) -> InvariantEvaluation:
    """INV_DUPLICATE_REFUND_IDEMPOTENT: Duplicate refund attempts must not double-refund."""
    if not ctx.refunds:
        return InvariantEvaluation(
            invariant_id="INV_DUPLICATE_REFUND_IDEMPOTENT",
            category="returns_refunds_loyalty",
            title="Duplicate refund idempotency guard",
            status="NOT_APPLICABLE",
            severity="critical",
            expected="Duplicate refund requests are idempotent or rejected.",
            actual="No refund transactions executed in twin.",
            policy_version=ctx.policy_version_label,
        )

    key_counts = Counter(r.idempotency_key for r in ctx.refunds if r.idempotency_key)
    refund_sig_counts: dict[tuple[Any, Decimal], list[Any]] = defaultdict(list)
    for ref in ctx.refunds:
        refund_sig_counts[(ref.order_id, quantize_money(ref.amount))].append(ref)

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for key, cnt in key_counts.items():
        if cnt > 1:
            violations.append({"idempotency_key": key, "refund_count": cnt, "reason": "dup_key"})

    order_map = {o.id: o for o in ctx.orders}
    for (order_id, amt), refs in refund_sig_counts.items():
        ord_obj = order_map.get(order_id)
        if ord_obj is None or len(refs) <= 1:
            continue
        if quantize_money(sum((r.amount for r in refs), Decimal("0.00"))) > quantize_money(
            ord_obj.total
        ):
            violations.append(
                {
                    "order_id": str(order_id),
                    "duplicate_amount": str(amt),
                    "refund_ids": [str(r.id) for r in refs],
                    "reason": "duplicate_refund_exceeds_order_total",
                }
            )
            for r in refs:
                trace_ids.extend(ctx.trace_ids_for_refund(r.id))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_DUPLICATE_REFUND_IDEMPOTENT",
            category="returns_refunds_loyalty",
            title="Duplicate refund idempotency guard",
            status="FAIL",
            severity="critical",
            expected="Duplicate refund requests produce at most one financial refund.",
            actual=f"Detected {len(violations)} duplicate refund violation(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_DUPLICATE_REFUND_IDEMPOTENT",
        category="returns_refunds_loyalty",
        title="Duplicate refund idempotency guard",
        status="PASS",
        severity="critical",
        expected="Duplicate refund requests produce at most one financial refund.",
        actual=f"Verified {len(ctx.refunds)} refund(s) for duplicate/idempotency safety.",
        policy_version=ctx.policy_version_label,
    )


def evaluate_return_eligible_qty(ctx: AuditContext) -> InvariantEvaluation:
    """INV_RETURN_ELIGIBLE_QTY: Enforce returnable quantity, partial-return, and window rules."""
    if not ctx.returns:
        return InvariantEvaluation(
            invariant_id="INV_RETURN_ELIGIBLE_QTY",
            category="returns_refunds_loyalty",
            title="Return quantity, partial-return & cross-channel window guard",
            status="NOT_APPLICABLE",
            severity="high",
            expected="Returned qty <= purchased qty and conforms to partial/window rules.",
            actual="No return records executed in twin.",
            policy_version=ctx.policy_version_label,
        )

    order_map = {o.id: o for o in ctx.orders}
    ret_qty_by_order_sku: dict[tuple[Any, str], int] = defaultdict(int)
    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for ret in ctx.returns:
        ret_qty_by_order_sku[(ret.order_id, ret.sku)] += ret.quantity
        ord_obj = order_map.get(ret.order_id)
        if ord_obj is None:
            violations.append({"return_id": str(ret.id), "reason": "orphan_return"})
            continue
        eff = ctx.effective_policy(ret.channel_code, ret.location_code)
        deadline = as_utc(ord_obj.created_at) + timedelta(days=eff.return_window_days)
        if as_utc(ret.created_at) > deadline:
            violations.append(
                {
                    "return_id": str(ret.id),
                    "order_id": str(ord_obj.id),
                    "return_channel": ret.channel_code,
                    "reason": "return_window_exceeded",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(ord_obj.id))

    for ln in ctx.order_lines:
        ord_obj = order_map.get(ln.order_id)
        if ord_obj is None:
            continue
        eff = ctx.effective_policy(ord_obj.channel_code, ord_obj.location_code)
        ledger_qty = ret_qty_by_order_sku.get((ln.order_id, ln.sku), 0)
        if ln.returned_quantity > ln.quantity or ledger_qty > ln.quantity:
            violations.append(
                {
                    "order_id": str(ln.order_id),
                    "sku": ln.sku,
                    "purchased_qty": ln.quantity,
                    "returned_quantity": max(ln.returned_quantity, ledger_qty),
                    "reason": "returned_qty_exceeds_purchased",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(ln.order_id))
        if not eff.allow_partial_returns and 0 < ledger_qty < ln.quantity:
            violations.append(
                {
                    "order_id": str(ln.order_id),
                    "sku": ln.sku,
                    "returned_qty": ledger_qty,
                    "purchased_qty": ln.quantity,
                    "reason": "partial_return_disallowed",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(ln.order_id))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_RETURN_ELIGIBLE_QTY",
            category="returns_refunds_loyalty",
            title="Return quantity, partial-return & cross-channel window guard",
            status="FAIL",
            severity="high",
            expected="Returned quantities <= purchased quantities and adhere to return policy.",
            actual=f"Detected {len(violations)} return policy/quantity violation(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_RETURN_ELIGIBLE_QTY",
        category="returns_refunds_loyalty",
        title="Return quantity, partial-return & cross-channel window guard",
        status="PASS",
        severity="high",
        expected="Returned quantities <= purchased quantities and adhere to return policy.",
        actual=f"Verified {len(ctx.returns)} cross-channel/in-channel return(s).",
        policy_version=ctx.policy_version_label,
    )


def evaluate_loyalty_consistency(ctx: AuditContext) -> InvariantEvaluation:
    """INV_LOYALTY_REVERSAL_CONSISTENT: Enforce loyalty compatibility & refund points reversal."""
    if not ctx.orders and not ctx.loyalty_entries:
        return InvariantEvaluation(
            invariant_id="INV_LOYALTY_REVERSAL_CONSISTENT",
            category="returns_refunds_loyalty",
            title="Loyalty earn, coupon compatibility & return reversal consistency",
            status="NOT_APPLICABLE",
            severity="high",
            expected="Loyalty points follow enablement, coupon compatibility, and reversal rules.",
            actual="No orders or loyalty transactions executed in twin.",
            policy_version=ctx.policy_version_label,
        )

    reversal_by_order: dict[Any, int] = defaultdict(int)
    for ent in ctx.loyalty_entries:
        if ent.order_id is not None and ent.entry_type == "refund_reversal":
            reversal_by_order[ent.order_id] += abs(ent.points_delta)

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for order in ctx.orders:
        eff = ctx.effective_policy(order.channel_code, order.location_code)
        if not eff.loyalty_enabled and (order.points_earned > 0 or order.points_redeemed > 0):
            violations.append(
                {
                    "order_id": str(order.id),
                    "points_earned": order.points_earned,
                    "points_redeemed": order.points_redeemed,
                    "reason": "loyalty_activity_while_disabled",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(order.id))
        if (
            not eff.allow_loyalty_with_coupons
            and order.points_redeemed > 0
            and order.applied_coupons
        ):
            violations.append(
                {
                    "order_id": str(order.id),
                    "points_redeemed": order.points_redeemed,
                    "applied_coupons": order.applied_coupons,
                    "reason": "loyalty_with_coupon_conflict",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(order.id))
        if (
            eff.loyalty_enabled
            and order.points_earned > 0
            and order.refunded_total > Decimal("0.00")
            and order.total > Decimal("0.00")
            and eff.reverse_points_on_return != "none"
        ):
            if eff.reverse_points_on_return == "full_on_any_return":
                expected_rev = order.points_earned
            else:
                ratio = min(Decimal("1"), order.refunded_total / order.total)
                expected_rev = int(Decimal(order.points_earned) * ratio)
            actual_rev = reversal_by_order.get(order.id, 0)
            if actual_rev < expected_rev:
                violations.append(
                    {
                        "order_id": str(order.id),
                        "expected_points_reversed": expected_rev,
                        "actual_points_reversed": actual_rev,
                        "policy_mode": eff.reverse_points_on_return,
                        "reason": "insufficient_loyalty_reversal_on_refund",
                    }
                )
                trace_ids.extend(ctx.trace_ids_for_order(order.id))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_LOYALTY_REVERSAL_CONSISTENT",
            category="returns_refunds_loyalty",
            title="Loyalty earn, coupon compatibility & return reversal consistency",
            status="FAIL",
            severity="high",
            expected="Loyalty points obey policy compatibility and reversal rules on refunds.",
            actual=f"Detected {len(violations)} loyalty consistency violation(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_LOYALTY_REVERSAL_CONSISTENT",
        category="returns_refunds_loyalty",
        title="Loyalty earn, coupon compatibility & return reversal consistency",
        status="PASS",
        severity="high",
        expected="Loyalty points obey policy compatibility and reversal rules on refunds.",
        actual=(
            f"Verified {len(ctx.orders)} order(s) and "
            f"{len(ctx.loyalty_entries)} ledger entry(ies)."
        ),
        policy_version=ctx.policy_version_label,
    )


def evaluate_order_state_transition(ctx: AuditContext) -> InvariantEvaluation:
    """INV_ORDER_STATE_TRANSITION: Order statuses must match line returns and cancellations."""
    if not ctx.orders:
        return InvariantEvaluation(
            invariant_id="INV_ORDER_STATE_TRANSITION",
            category="transaction_integrity",
            title="Order lifecycle state consistency",
            status="NOT_APPLICABLE",
            severity="medium",
            expected="All order states match valid transitions and line return totals.",
            actual="No orders created in twin.",
            policy_version=ctx.policy_version_label,
        )

    valid_states = {"completed", "cancelled", "partially_returned", "returned"}
    violations: list[dict[str, Any]] = []
    for order in ctx.orders:
        if order.status not in valid_states:
            violations.append({"order_id": str(order.id), "status": order.status})
            continue
        lines = ctx.lines_for_order(order.id)
        if order.status == "cancelled" and any(ln.returned_quantity > 0 for ln in lines):
            violations.append(
                {"order_id": str(order.id), "reason": "cancelled_order_has_returns"}
            )
        if order.status == "returned" and lines and not all(
            ln.returned_quantity >= ln.quantity for ln in lines
        ):
            violations.append(
                {"order_id": str(order.id), "reason": "returned_status_with_unreturned_lines"}
            )

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_ORDER_STATE_TRANSITION",
            category="transaction_integrity",
            title="Order lifecycle state consistency",
            status="FAIL",
            severity="medium",
            expected="Order statuses match line return quantities and cancellation state.",
            actual=f"Detected {len(violations)} invalid order state(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
        )

    return InvariantEvaluation(
        invariant_id="INV_ORDER_STATE_TRANSITION",
        category="transaction_integrity",
        title="Order lifecycle state consistency",
        status="PASS",
        severity="medium",
        expected="Order statuses match line return quantities and cancellation state.",
        actual=f"Verified {len(ctx.orders)} order state(s).",
        policy_version=ctx.policy_version_label,
    )


def evaluate_failed_checkout_no_reservation(ctx: AuditContext) -> InvariantEvaluation:
    """INV_FAILED_CHECKOUT_NO_RESERVATION: Rejected checkouts must leave zero stock mutation."""
    rejected_checkouts = [
        tr
        for tr in ctx.traces
        if tr.command_name == "checkout" and tr.result_status == "rejected"
    ]
    if not rejected_checkouts:
        return InvariantEvaluation(
            invariant_id="INV_FAILED_CHECKOUT_NO_RESERVATION",
            category="transaction_integrity",
            title="Failed checkout rollback & zero-stray-mutation guard",
            status="NOT_APPLICABLE",
            severity="high",
            expected="Rejected checkouts leave inventory state_before == state_after.",
            actual="No rejected checkout attempts recorded in twin.",
            policy_version=ctx.policy_version_label,
        )

    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []
    for tr in rejected_checkouts:
        if tr.state_before != tr.state_after:
            violations.append(
                {
                    "trace_id": str(tr.id),
                    "actor_key": tr.actor_key,
                    "state_before": tr.state_before,
                    "state_after": tr.state_after,
                }
            )
            trace_ids.append(str(tr.id))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_FAILED_CHECKOUT_NO_RESERVATION",
            category="transaction_integrity",
            title="Failed checkout rollback & zero-stray-mutation guard",
            status="FAIL",
            severity="critical",
            expected="Rejected checkouts roll back cleanly with state_before == state_after.",
            actual=f"Detected {len(violations)} rejected checkout(s) with stray state mutations.",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_FAILED_CHECKOUT_NO_RESERVATION",
        category="transaction_integrity",
        title="Failed checkout rollback & zero-stray-mutation guard",
        status="PASS",
        severity="high",
        expected="Rejected checkouts roll back cleanly with state_before == state_after.",
        actual=f"Verified clean rollback across {len(rejected_checkouts)} rejected checkout(s).",
        policy_version=ctx.policy_version_label,
    )
