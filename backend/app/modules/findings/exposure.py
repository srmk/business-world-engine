"""Deterministic financial exposure estimation (explicitly labeled as estimates)."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from simulation.digital_twin.models import TwinOrder, TwinPrice
from simulation.invariants.models import SimulationFindingRecord
from simulation.transactions.policy import quantize_money


def estimate_finding_exposure(
    finding: SimulationFindingRecord,
    *,
    orders: list[TwinOrder],
    prices: list[TwinPrice],
    currency: str = "USD",
) -> dict[str, Any]:
    """Estimate potential exposure with explicit formula, assumptions, and uncertainty."""
    affected_count = max(1, len(finding.affected_entities))
    avg_order_value = (
        quantize_money(
            sum((o.total for o in orders), Decimal("0.00")) / Decimal(len(orders))
        )
        if orders
        else Decimal("0.00")
    )
    ref_unit_price = (
        quantize_money(
            sum(
                (p.sale_price if p.sale_price is not None else p.list_price for p in prices),
                Decimal("0.00"),
            )
            / Decimal(len(prices))
        )
        if prices
        else Decimal("0.00")
    )

    basis = avg_order_value if avg_order_value > Decimal("0.00") else ref_unit_price
    estimated = quantize_money(Decimal(affected_count) * basis)
    uncertainty = "low" if (orders and prices) else ("medium" if prices else "high")

    if finding.invariant_id in {"INV_SINGLE_UNIT_NO_OVERSELL", "INV_STOCK_NON_NEGATIVE"}:
        formula = "affected_oversell_events * unit_selling_price"
        basis = ref_unit_price if ref_unit_price > Decimal("0.00") else avg_order_value
        estimated = quantize_money(Decimal(affected_count) * basis)
        assumptions = [
            "Each oversold or negative-ATS transaction incurs fulfillment remediation cost.",
            "Valued at current Digital Twin selling price; does not extrapolate to future demand.",
        ]
    elif finding.invariant_id in {"INV_REFUND_ELIGIBLE_AMOUNT", "INV_DUPLICATE_REFUND_IDEMPOTENT"}:
        excess = Decimal("0.00")
        for ent in finding.affected_entities:
            if "refund_ledger_sum" in ent and "order_total" in ent:
                diff = Decimal(str(ent["refund_ledger_sum"])) - Decimal(str(ent["order_total"]))
                if diff > Decimal("0.00"):
                    excess += diff
            elif "duplicate_amount" in ent:
                excess += Decimal(str(ent["duplicate_amount"]))
        if excess > Decimal("0.00"):
            estimated = quantize_money(excess)
            formula = "sum(refunded_amount_exceeding_paid_order_total)"
            basis = estimated
        else:
            formula = "affected_refund_incidents * average_order_value"
        assumptions = [
            "Measured solely from excess/duplicate refunds observed in simulated orders.",
            "Assumes duplicate refunds are unrecovered unless payment processor blocks settlement.",
        ]
    elif finding.invariant_id in {"INV_MARGIN_FLOOR", "INV_PRICE_FLOOR", "INV_DISCOUNT_LIMIT"}:
        formula = "affected_discounted_lines * average_unit_price_basis"
        assumptions = [
            "Estimated across simulated transactions violating price, margin, or discount floors.",
            "Does not assume campaign-wide traffic volume beyond simulated journeys.",
        ]
    else:
        formula = "affected_transactions * reference_order_value"
        assumptions = [
            "Indicative per-incident exposure bounded strictly to simulated transactions.",
            "Requires human review before estimating live launch impact.",
        ]

    estimated_str = str(estimated.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return {
        "is_estimate": True,
        "disclaimer": "Estimated simulated exposure only; not actual realized financial loss.",
        "currency": currency,
        "estimated_amount": estimated_str,
        "formula": formula,
        "affected_transaction_count": affected_count,
        "unit_price_or_margin_basis": str(basis.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "time_horizon": "Simulated test window only (non-extrapolated)",
        "uncertainty": uncertainty,
        "assumptions": assumptions,
    }
