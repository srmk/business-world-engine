"""Shared types and evidence-lookup helpers for deterministic invariant evaluation."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.app.modules.configurations.schemas import BusinessPolicyPayload
from simulation.digital_twin.models import (
    DigitalTwinWorkspace,
    TwinCoupon,
    TwinCouponRedemption,
    TwinInventoryPosition,
    TwinInventoryReservation,
    TwinLoyaltyAccount,
    TwinLoyaltyEntry,
    TwinOrder,
    TwinOrderLine,
    TwinPrice,
    TwinPromotion,
    TwinRefund,
    TwinReturn,
    TwinTraceEvent,
)
from simulation.transactions.policy import EffectiveChannelPolicy, resolve_effective_policy

InvariantStatus = Literal["PASS", "FAIL", "NOT_APPLICABLE", "UNVERIFIED", "ERROR"]
FindingSeverity = Literal["critical", "high", "medium", "low", "informational"]


def as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class InvariantEvaluation(BaseModel):
    """Deterministic result of evaluating one invariant against Digital Twin state."""

    invariant_id: str
    category: str
    title: str
    status: InvariantStatus
    severity: FindingSeverity
    expected: str
    actual: str
    policy_version: str
    entity_references: list[dict[str, Any]] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


@dataclass
class AuditContext:
    """Immutable bundle of policy, baseline, and Digital Twin state for deterministic audit."""

    workspace: DigitalTwinWorkspace
    policy: BusinessPolicyPayload
    raw_policy: dict[str, Any]
    policy_version_label: str
    positions: list[TwinInventoryPosition]
    reservations: list[TwinInventoryReservation]
    prices: list[TwinPrice]
    promotions: list[TwinPromotion]
    coupons: list[TwinCoupon]
    coupon_redemptions: list[TwinCouponRedemption]
    orders: list[TwinOrder]
    order_lines: list[TwinOrderLine]
    returns: list[TwinReturn]
    refunds: list[TwinRefund]
    loyalty_accounts: list[TwinLoyaltyAccount]
    loyalty_entries: list[TwinLoyaltyEntry]
    traces: list[TwinTraceEvent]

    def effective_policy(self, channel_code: str, location_code: str) -> EffectiveChannelPolicy:
        return resolve_effective_policy(
            self.raw_policy, channel_code=channel_code, location_code=location_code
        )

    def lines_for_order(self, order_id: Any) -> list[TwinOrderLine]:
        return [ln for ln in self.order_lines if ln.order_id == order_id]

    def trace_ids_for_order(self, order_id: Any) -> list[str]:
        oid = str(order_id)
        return [
            str(tr.id)
            for tr in self.traces
            if str(tr.entity_refs.get("order_id", "")) == oid
        ]

    def trace_ids_for_sku(self, sku: str) -> list[str]:
        return [
            str(tr.id)
            for tr in self.traces
            if str(tr.entity_refs.get("sku", "")) == sku
            or str(tr.validated_inputs.get("sku", "")) == sku
        ]

    def trace_ids_for_coupon(self, code: str) -> list[str]:
        up = code.upper()
        return [
            str(tr.id)
            for tr in self.traces
            if str(tr.entity_refs.get("coupon_code", "")).upper() == up
            or str(tr.validated_inputs.get("coupon_code", "")).upper() == up
        ]

    def trace_ids_for_refund(self, refund_id: Any) -> list[str]:
        rid = str(refund_id)
        return [
            str(tr.id)
            for tr in self.traces
            if str(tr.entity_refs.get("refund_id", "")) == rid
        ]


def dedupe_str(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def pct_str(val: Decimal) -> str:
    return f"{val.quantize(Decimal('0.01'))}%"
