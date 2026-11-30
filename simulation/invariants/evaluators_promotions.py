"""Promotion stacking, single-use coupon atomicity, and coupon validity invariants."""

from collections import Counter
from typing import Any

from simulation.invariants.types import AuditContext, InvariantEvaluation, as_utc, dedupe_str


def evaluate_promo_stacking(ctx: AuditContext) -> InvariantEvaluation:
    """INV_PROMO_STACKING: Incompatible or disallowed promotions must not stack."""
    active_orders = [o for o in ctx.orders if o.status != "cancelled"]
    if not active_orders:
        return InvariantEvaluation(
            invariant_id="INV_PROMO_STACKING",
            category="promotions_coupons",
            title="Promotion stacking & incompatibility guard",
            status="NOT_APPLICABLE",
            severity="high",
            expected="Disallowed or incompatible promotions never stack on an order.",
            actual="No non-cancelled orders executed in twin.",
            policy_version=ctx.policy_version_label,
        )

    promo_by_code = {p.code.upper(): p for p in ctx.promotions}
    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for order in active_orders:
        promos = [p.upper() for p in order.applied_promotions]
        if len(promos) <= 1:
            continue
        eff = ctx.effective_policy(order.channel_code, order.location_code)
        if not eff.allow_promotion_stacking:
            violations.append(
                {
                    "order_id": str(order.id),
                    "applied_promotions": promos,
                    "reason": "stacking_disabled_by_policy",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(order.id))
            continue

        non_stackable = [
            c for c in promos if c in promo_by_code and not promo_by_code[c].stackable
        ]
        if non_stackable:
            violations.append(
                {
                    "order_id": str(order.id),
                    "applied_promotions": promos,
                    "non_stackable_promotions": non_stackable,
                    "reason": "non_stackable_promo_combined",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(order.id))

        for i, c1 in enumerate(promos):
            for c2 in promos[i + 1 :]:
                pair = (c1, c2) if c1 <= c2 else (c2, c1)
                if pair in eff.incompatible_promotion_pairs:
                    violations.append(
                        {
                            "order_id": str(order.id),
                            "incompatible_pair": list(pair),
                            "reason": "incompatible_promotion_pair",
                        }
                    )
                    trace_ids.extend(ctx.trace_ids_for_order(order.id))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_PROMO_STACKING",
            category="promotions_coupons",
            title="Promotion stacking & incompatibility guard",
            status="FAIL",
            severity="high",
            expected="No order stacks disallowed, non-stackable, or incompatible promotions.",
            actual=f"Detected {len(violations)} promotion stacking violation(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_PROMO_STACKING",
        category="promotions_coupons",
        title="Promotion stacking & incompatibility guard",
        status="PASS",
        severity="high",
        expected="No order stacks disallowed or incompatible promotions.",
        actual=f"Verified {len(active_orders)} order(s) for promotion compatibility.",
        policy_version=ctx.policy_version_label,
    )


def evaluate_coupon_single_use_atomic(ctx: AuditContext) -> InvariantEvaluation:
    """INV_COUPON_SINGLE_USE_ATOMIC: Single-use coupons must never be redeemed more than once."""
    single_use_coupons = [c for c in ctx.coupons if c.single_use]
    if not single_use_coupons:
        return InvariantEvaluation(
            invariant_id="INV_COUPON_SINGLE_USE_ATOMIC",
            category="promotions_coupons",
            title="Single-use coupon atomicity",
            status="NOT_APPLICABLE",
            severity="critical",
            expected="Single-use coupons allow at most 1 redemption.",
            actual="No single-use coupons defined in twin.",
            policy_version=ctx.policy_version_label,
        )

    redemption_counts = Counter(r.coupon_code.upper() for r in ctx.coupon_redemptions)
    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for coupon in single_use_coupons:
        code = coupon.code.upper()
        red_count = redemption_counts.get(code, 0)
        if coupon.uses_count > 1 or red_count > 1:
            violations.append(
                {
                    "coupon_code": code,
                    "uses_count": coupon.uses_count,
                    "redemption_rows": red_count,
                }
            )
            trace_ids.extend(ctx.trace_ids_for_coupon(code))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_COUPON_SINGLE_USE_ATOMIC",
            category="promotions_coupons",
            title="Single-use coupon atomicity",
            status="FAIL",
            severity="critical",
            expected="Every single-use coupon has uses_count <= 1 and at most 1 redemption.",
            actual=f"Detected {len(violations)} single-use coupon over-redemption(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_COUPON_SINGLE_USE_ATOMIC",
        category="promotions_coupons",
        title="Single-use coupon atomicity",
        status="PASS",
        severity="critical",
        expected="Every single-use coupon has at most 1 redemption.",
        actual=f"Verified {len(single_use_coupons)} single-use coupon(s).",
        policy_version=ctx.policy_version_label,
    )


def evaluate_coupon_validity(ctx: AuditContext) -> InvariantEvaluation:
    """INV_COUPON_VALIDITY: Enforce max_uses, per_customer_limit, expiry, and promo mixing."""
    if not ctx.coupons and not ctx.coupon_redemptions:
        return InvariantEvaluation(
            invariant_id="INV_COUPON_VALIDITY",
            category="promotions_coupons",
            title="Coupon limits, validity window & promotion compatibility",
            status="NOT_APPLICABLE",
            severity="high",
            expected="Coupons respect max_uses, per-customer caps, expiry, and policy rules.",
            actual="No coupons defined in twin.",
            policy_version=ctx.policy_version_label,
        )

    coupon_map = {c.code.upper(): c for c in ctx.coupons}
    total_counts = Counter(r.coupon_code.upper() for r in ctx.coupon_redemptions)
    actor_counts = Counter(
        (r.coupon_code.upper(), r.actor_key) for r in ctx.coupon_redemptions
    )
    violations: list[dict[str, Any]] = []
    trace_ids: list[str] = []

    for coupon in ctx.coupons:
        code = coupon.code.upper()
        used = max(coupon.uses_count, total_counts.get(code, 0))
        if coupon.max_uses is not None and used > coupon.max_uses:
            violations.append(
                {
                    "coupon_code": code,
                    "uses": used,
                    "max_uses": coupon.max_uses,
                    "reason": "max_uses",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_coupon(code))
        if coupon.per_customer_limit is not None:
            for (c_code, actor), cnt in actor_counts.items():
                if c_code == code and cnt > coupon.per_customer_limit:
                    violations.append(
                        {
                            "coupon_code": code,
                            "actor_key": actor,
                            "uses_by_actor": cnt,
                            "per_customer_limit": coupon.per_customer_limit,
                            "reason": "per_customer_limit",
                        }
                    )
                    trace_ids.extend(ctx.trace_ids_for_coupon(code))

    for red in ctx.coupon_redemptions:
        c_obj = coupon_map.get(red.coupon_code.upper())
        if (
            c_obj is not None
            and ctx.policy.coupon_rules.enforce_validity_window
            and c_obj.expires_at is not None
            and as_utc(red.created_at) > as_utc(c_obj.expires_at)
        ):
            violations.append(
                {
                    "coupon_code": c_obj.code,
                    "redemption_id": str(red.id),
                    "redeemed_at": as_utc(red.created_at).isoformat(),
                    "expires_at": as_utc(c_obj.expires_at).isoformat(),
                    "reason": "expired_coupon_redeemed",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_coupon(c_obj.code))

    for order in ctx.orders:
        if order.status == "cancelled":
            continue
        eff = ctx.effective_policy(order.channel_code, order.location_code)
        if len(order.applied_coupons) > eff.max_coupons_per_order:
            violations.append(
                {
                    "order_id": str(order.id),
                    "applied_coupons": order.applied_coupons,
                    "max_coupons_per_order": eff.max_coupons_per_order,
                    "reason": "max_coupons_per_order",
                }
            )
            trace_ids.extend(ctx.trace_ids_for_order(order.id))
        if order.applied_coupons and not eff.allow_coupon_with_promotion:
            owned_promos = {
                coupon_map[c.upper()].promotion_code.upper()
                for c in order.applied_coupons
                if c.upper() in coupon_map
            }
            extra = [p for p in order.applied_promotions if p.upper() not in owned_promos]
            if extra:
                violations.append(
                    {
                        "order_id": str(order.id),
                        "applied_coupons": order.applied_coupons,
                        "extra_promotions": extra,
                        "reason": "coupon_with_promotion_conflict",
                    }
                )
                trace_ids.extend(ctx.trace_ids_for_order(order.id))

    if violations:
        return InvariantEvaluation(
            invariant_id="INV_COUPON_VALIDITY",
            category="promotions_coupons",
            title="Coupon limits, validity window & promotion compatibility",
            status="FAIL",
            severity="high",
            expected="Coupon usage, expiry, per-order caps, and promo rules are respected.",
            actual=f"Detected {len(violations)} coupon validity/compatibility violation(s).",
            policy_version=ctx.policy_version_label,
            entity_references=violations,
            evidence_references=dedupe_str(trace_ids),
        )

    return InvariantEvaluation(
        invariant_id="INV_COUPON_VALIDITY",
        category="promotions_coupons",
        title="Coupon limits, validity window & promotion compatibility",
        status="PASS",
        severity="high",
        expected="Coupon usage, expiry, per-order caps, and promo rules are respected.",
        actual=(
            f"Verified {len(ctx.coupons)} coupon(s) and "
            f"{len(ctx.coupon_redemptions)} redemption(s)."
        ),
        policy_version=ctx.policy_version_label,
    )
