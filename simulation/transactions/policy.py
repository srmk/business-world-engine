"""Channel/location policy resolver and deterministic decimal calculations."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from backend.app.modules.configurations.schemas import BusinessPolicyPayload
from simulation.digital_twin.models import TwinInventoryPosition, TwinPromotion

MONEY_QUANT = Decimal("0.01")
HUNDRED = Decimal("100")


def quantize_money(value: Decimal) -> Decimal:
    """Round monetary decimal cleanly to 2 decimal places using ROUND_HALF_UP."""
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class EffectiveChannelPolicy:
    """Resolved retailer policy for a specific channel and location."""

    minimum_selling_price: Decimal | None
    allow_sale_below_cost: bool
    minimum_net_margin_pct: Decimal
    max_item_discount_pct: Decimal
    max_order_discount_pct: Decimal
    max_order_discount_amount: Decimal | None
    allow_promotion_stacking: bool
    incompatible_promotion_pairs: frozenset[tuple[str, str]]
    stacking_priority_mode: str
    max_coupons_per_order: int
    allow_coupon_with_promotion: bool
    enforce_single_use_atomicity: bool
    enforce_validity_window: bool
    availability_formula: str
    allow_negative_available_to_sell: bool
    reservation_ttl_seconds: int
    concurrency_control_mode: str
    safety_stock_buffer: int
    max_quantity_per_sku: int | None
    max_order_total: Decimal | None
    require_reservation_before_commit: bool
    return_window_days: int
    allow_partial_returns: bool
    max_refund_exceeds_paid_amount: bool
    idempotent_refund_enforcement: bool
    restock_on_return: bool
    loyalty_enabled: bool
    earn_points_per_currency_unit: Decimal | None
    point_redemption_value: Decimal | None
    allow_loyalty_with_coupons: bool
    reverse_points_on_return: str


def resolve_effective_policy(
    raw_policy: dict[str, Any],
    *,
    channel_code: str,
    location_code: str,
) -> EffectiveChannelPolicy:
    """Validate and resolve BusinessPolicyPayload with channel and location overrides."""
    policy = BusinessPolicyPayload.model_validate(raw_policy)
    ch_upper = channel_code.strip().upper()
    loc_upper = location_code.strip().upper()

    min_selling_price = policy.pricing_cost.minimum_selling_price
    min_margin_pct = policy.margin_thresholds.minimum_net_margin_pct
    max_order_discount_pct = policy.discount_limits.max_order_discount_pct
    allow_promo_stacking = policy.promotion_compatibility.allow_promotion_stacking
    max_coupons = policy.coupon_rules.max_coupons_per_order
    safety_stock_buffer = policy.inventory_policy.default_safety_stock
    reservation_ttl = policy.inventory_policy.reservation_ttl_seconds
    allow_negative_ats = policy.inventory_policy.allow_negative_available_to_sell

    for ch_ov in policy.overrides.channel_overrides:
        if ch_ov.channel_code == ch_upper:
            if ch_ov.minimum_selling_price is not None:
                min_selling_price = ch_ov.minimum_selling_price
            if ch_ov.minimum_net_margin_pct is not None:
                min_margin_pct = ch_ov.minimum_net_margin_pct
            if ch_ov.max_order_discount_pct is not None:
                max_order_discount_pct = ch_ov.max_order_discount_pct
            if ch_ov.allow_promotion_stacking is not None:
                allow_promo_stacking = ch_ov.allow_promotion_stacking
            if ch_ov.max_coupons_per_order is not None:
                max_coupons = ch_ov.max_coupons_per_order
            if ch_ov.safety_stock_buffer is not None:
                safety_stock_buffer = ch_ov.safety_stock_buffer

    for loc_ov in policy.overrides.location_overrides:
        if loc_ov.location_code == loc_upper:
            if loc_ov.safety_stock_buffer is not None:
                safety_stock_buffer = loc_ov.safety_stock_buffer
            if loc_ov.reservation_ttl_seconds is not None:
                reservation_ttl = loc_ov.reservation_ttl_seconds
            if loc_ov.allow_negative_available_to_sell is not None:
                allow_negative_ats = loc_ov.allow_negative_available_to_sell

    pairs = frozenset(
        tuple(sorted((a.upper(), b.upper())))
        for a, b in policy.promotion_compatibility.incompatible_promotion_pairs
    )
    normalized_pairs = frozenset((p[0], p[1]) for p in pairs if len(p) == 2)

    return EffectiveChannelPolicy(
        minimum_selling_price=min_selling_price,
        allow_sale_below_cost=policy.pricing_cost.allow_sale_below_cost,
        minimum_net_margin_pct=min_margin_pct,
        max_item_discount_pct=policy.discount_limits.max_item_discount_pct,
        max_order_discount_pct=max_order_discount_pct,
        max_order_discount_amount=policy.discount_limits.max_order_discount_amount,
        allow_promotion_stacking=allow_promo_stacking,
        incompatible_promotion_pairs=normalized_pairs,
        stacking_priority_mode=policy.promotion_compatibility.stacking_priority_mode,
        max_coupons_per_order=max_coupons,
        allow_coupon_with_promotion=policy.coupon_rules.allow_coupon_with_promotion,
        enforce_single_use_atomicity=policy.coupon_rules.enforce_single_use_atomicity,
        enforce_validity_window=policy.coupon_rules.enforce_validity_window,
        availability_formula=policy.inventory_policy.availability_formula,
        allow_negative_available_to_sell=allow_negative_ats,
        reservation_ttl_seconds=reservation_ttl,
        concurrency_control_mode=policy.inventory_policy.concurrency_control_mode,
        safety_stock_buffer=safety_stock_buffer,
        max_quantity_per_sku=policy.order_checkout.max_quantity_per_sku,
        max_order_total=policy.order_checkout.max_order_total,
        require_reservation_before_commit=policy.order_checkout.require_reservation_before_commit,
        return_window_days=policy.return_refund.return_window_days,
        allow_partial_returns=policy.return_refund.allow_partial_returns,
        max_refund_exceeds_paid_amount=policy.return_refund.max_refund_exceeds_paid_amount,
        idempotent_refund_enforcement=policy.return_refund.idempotent_refund_enforcement,
        restock_on_return=policy.return_refund.restock_on_return,
        loyalty_enabled=policy.loyalty_rules.loyalty_enabled,
        earn_points_per_currency_unit=policy.loyalty_rules.earn_points_per_currency_unit,
        point_redemption_value=policy.loyalty_rules.point_redemption_value,
        allow_loyalty_with_coupons=policy.loyalty_rules.allow_loyalty_with_coupons,
        reverse_points_on_return=policy.loyalty_rules.reverse_points_on_return,
    )


def compute_effective_safety_stock(
    pos: TwinInventoryPosition, policy: EffectiveChannelPolicy
) -> int:
    """Use the larger of position safety_stock or policy safety_stock_buffer."""
    return max(pos.safety_stock, policy.safety_stock_buffer)


def compute_available_to_sell(
    pos: TwinInventoryPosition, policy: EffectiveChannelPolicy
) -> int:
    """Deterministic available-to-sell calculation per configured inventory formula."""
    if policy.availability_formula == "on_hand_only":
        return pos.on_hand
    if policy.availability_formula == "on_hand_minus_reserved":
        return pos.on_hand - pos.reserved
    eff_safety = compute_effective_safety_stock(pos, policy)
    return pos.on_hand - pos.reserved - pos.allocated - eff_safety


def calculate_promotion_discount(
    subtotal: Decimal,
    promotions: list[TwinPromotion],
    policy: EffectiveChannelPolicy,
) -> tuple[Decimal, list[str]]:
    """Evaluate selected promotions deterministically under stacking and discount limits."""
    if not promotions or subtotal <= Decimal("0"):
        return Decimal("0.00"), []

    ordered = sorted(promotions, key=lambda p: (p.priority, p.code))

    # Check incompatible promotion pairs when more than 1 promotion is requested
    codes_upper = [p.code.upper() for p in ordered]
    if len(codes_upper) > 1:
        if not policy.allow_promotion_stacking:
            # Select single best/highest-priority promotion per stacking_priority_mode
            if policy.stacking_priority_mode == "best_for_customer":
                best = max(
                    ordered,
                    key=lambda p: _single_promo_amount(subtotal, p),
                )
                ordered = [best]
            else:
                ordered = [ordered[0]]
        else:
            for idx, c1 in enumerate(codes_upper):
                for c2 in codes_upper[idx + 1 :]:
                    pair = (c1, c2) if c1 <= c2 else (c2, c1)
                    if pair in policy.incompatible_promotion_pairs:
                        raise ValueError(
                            f"Promotions '{c1}' and '{c2}' are mutually incompatible."
                        )

    running = subtotal
    total_discount = Decimal("0.00")
    applied_codes: list[str] = []

    for promo in ordered:
        if not promo.stackable and len(ordered) > 1 and not policy.allow_promotion_stacking:
            continue
        disc = _single_promo_amount(running, promo)
        total_discount += disc
        running = max(Decimal("0.00"), running - disc)
        applied_codes.append(promo.code.upper())

    total_discount = quantize_money(total_discount)
    max_pct_amount = quantize_money(subtotal * policy.max_order_discount_pct / HUNDRED)
    if total_discount > max_pct_amount:
        raise ValueError(
            f"Discount {total_discount} exceeds max_order_discount_pct cap ({max_pct_amount})."
        )
    if (
        policy.max_order_discount_amount is not None
        and total_discount > policy.max_order_discount_amount
    ):
        raise ValueError(
            f"Discount {total_discount} exceeds max_order_discount_amount "
            f"({policy.max_order_discount_amount})."
        )
    return min(subtotal, total_discount), applied_codes


def _single_promo_amount(base: Decimal, promo: TwinPromotion) -> Decimal:
    if promo.discount_type == "percentage":
        return quantize_money(base * promo.discount_value / HUNDRED)
    if promo.discount_type == "fixed_amount":
        return quantize_money(min(base, promo.discount_value))
    return Decimal("0.00")
