"""Deterministic invariant auditor orchestrating all 17 checks and finding persistence."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.configurations.models import BusinessConfigurationVersion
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
from simulation.invariants.evaluators_inventory import (
    evaluate_duplicate_cmd_idempotent,
    evaluate_reservation_consistency,
    evaluate_single_unit_no_oversell,
    evaluate_stock_non_negative,
)
from simulation.invariants.evaluators_pricing import (
    evaluate_channel_price_policy,
    evaluate_discount_limit,
    evaluate_margin_floor,
    evaluate_price_floor,
)
from simulation.invariants.evaluators_promotions import (
    evaluate_coupon_single_use_atomic,
    evaluate_coupon_validity,
    evaluate_promo_stacking,
)
from simulation.invariants.evaluators_returns_loyalty import (
    evaluate_duplicate_refund_idempotent,
    evaluate_failed_checkout_no_reservation,
    evaluate_loyalty_consistency,
    evaluate_order_state_transition,
    evaluate_refund_eligible_amount,
    evaluate_return_eligible_qty,
)
from simulation.invariants.models import (
    DigitalTwinAuditRun,
    InvariantResultRecord,
    SimulationFindingRecord,
)
from simulation.invariants.types import AuditContext, InvariantEvaluation

EVALUATORS: tuple[Callable[[AuditContext], InvariantEvaluation], ...] = (
    evaluate_price_floor,
    evaluate_margin_floor,
    evaluate_discount_limit,
    evaluate_channel_price_policy,
    evaluate_promo_stacking,
    evaluate_coupon_single_use_atomic,
    evaluate_coupon_validity,
    evaluate_stock_non_negative,
    evaluate_single_unit_no_oversell,
    evaluate_reservation_consistency,
    evaluate_duplicate_cmd_idempotent,
    evaluate_refund_eligible_amount,
    evaluate_duplicate_refund_idempotent,
    evaluate_return_eligible_qty,
    evaluate_loyalty_consistency,
    evaluate_order_state_transition,
    evaluate_failed_checkout_no_reservation,
)


class InvariantAuditError(ValueError):
    """Raised when the target Digital Twin or configuration cannot be audited."""


@dataclass(frozen=True)
class AuditBundle:
    """Persisted audit run, all 17 invariant records, and any emitted finding records."""

    audit_run: DigitalTwinAuditRun
    invariant_results: list[InvariantResultRecord]
    findings: list[SimulationFindingRecord]


class InvariantAuditor:
    """Runs deterministic, LLM-free business-rule verification on Digital Twin state."""

    def load_context(
        self,
        session: Session,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
    ) -> AuditContext:
        ws = session.scalar(
            select(DigitalTwinWorkspace).where(
                DigitalTwinWorkspace.id == twin_id,
                DigitalTwinWorkspace.tenant_id == tenant_id,
            )
        )
        if ws is None:
            raise InvariantAuditError("Digital Twin workspace not found.")

        cfg_ver = session.scalar(
            select(BusinessConfigurationVersion).where(
                BusinessConfigurationVersion.id == ws.business_configuration_version_id,
                BusinessConfigurationVersion.tenant_id == tenant_id,
            )
        )
        if cfg_ver is None:
            raise InvariantAuditError("Pinned business configuration version not found.")

        policy = BusinessPolicyPayload.model_validate(cfg_ver.policy_payload)
        policy_label = f"v{cfg_ver.version_number}:{cfg_ver.content_hash[:10]}"

        return AuditContext(
            workspace=ws,
            policy=policy,
            raw_policy=cfg_ver.policy_payload,
            policy_version_label=policy_label,
            positions=list(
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
            ),
            reservations=list(
                session.scalars(
                    select(TwinInventoryReservation).where(
                        TwinInventoryReservation.twin_id == twin_id,
                        TwinInventoryReservation.tenant_id == tenant_id,
                    )
                ).all()
            ),
            prices=list(
                session.scalars(
                    select(TwinPrice)
                    .where(TwinPrice.twin_id == twin_id, TwinPrice.tenant_id == tenant_id)
                    .order_by(TwinPrice.sku.asc(), TwinPrice.channel_code.asc())
                ).all()
            ),
            promotions=list(
                session.scalars(
                    select(TwinPromotion).where(
                        TwinPromotion.twin_id == twin_id, TwinPromotion.tenant_id == tenant_id
                    )
                ).all()
            ),
            coupons=list(
                session.scalars(
                    select(TwinCoupon).where(
                        TwinCoupon.twin_id == twin_id, TwinCoupon.tenant_id == tenant_id
                    )
                ).all()
            ),
            coupon_redemptions=list(
                session.scalars(
                    select(TwinCouponRedemption).where(
                        TwinCouponRedemption.twin_id == twin_id,
                        TwinCouponRedemption.tenant_id == tenant_id,
                    )
                ).all()
            ),
            orders=list(
                session.scalars(
                    select(TwinOrder)
                    .where(TwinOrder.twin_id == twin_id, TwinOrder.tenant_id == tenant_id)
                    .order_by(TwinOrder.created_at.asc())
                ).all()
            ),
            order_lines=list(
                session.scalars(
                    select(TwinOrderLine).where(
                        TwinOrderLine.twin_id == twin_id, TwinOrderLine.tenant_id == tenant_id
                    )
                ).all()
            ),
            returns=list(
                session.scalars(
                    select(TwinReturn).where(
                        TwinReturn.twin_id == twin_id, TwinReturn.tenant_id == tenant_id
                    )
                ).all()
            ),
            refunds=list(
                session.scalars(
                    select(TwinRefund).where(
                        TwinRefund.twin_id == twin_id, TwinRefund.tenant_id == tenant_id
                    )
                ).all()
            ),
            loyalty_accounts=list(
                session.scalars(
                    select(TwinLoyaltyAccount).where(
                        TwinLoyaltyAccount.twin_id == twin_id,
                        TwinLoyaltyAccount.tenant_id == tenant_id,
                    )
                ).all()
            ),
            loyalty_entries=list(
                session.scalars(
                    select(TwinLoyaltyEntry).where(
                        TwinLoyaltyEntry.twin_id == twin_id,
                        TwinLoyaltyEntry.tenant_id == tenant_id,
                    )
                ).all()
            ),
            traces=list(
                session.scalars(
                    select(TwinTraceEvent)
                    .where(TwinTraceEvent.twin_id == twin_id, TwinTraceEvent.tenant_id == tenant_id)
                    .order_by(TwinTraceEvent.created_at.asc())
                ).all()
            ),
        )

    def audit_twin(
        self,
        session: Session,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
        created_by_user_id: uuid.UUID | None = None,
    ) -> AuditBundle:
        """Evaluate all 17 deterministic invariants and persist audit + finding records."""
        ctx = self.load_context(session, tenant_id=tenant_id, twin_id=twin_id)
        evaluations: list[InvariantEvaluation] = [fn(ctx) for fn in EVALUATORS]

        passed_count = sum(1 for e in evaluations if e.status == "PASS")
        failed_count = sum(1 for e in evaluations if e.status == "FAIL")
        unverified_count = sum(1 for e in evaluations if e.status == "UNVERIFIED")
        na_count = sum(1 for e in evaluations if e.status == "NOT_APPLICABLE")
        err_count = sum(1 for e in evaluations if e.status == "ERROR")

        if failed_count > 0 or err_count > 0:
            overall = "FAIL"
        elif unverified_count > 0:
            overall = "UNVERIFIED"
        else:
            overall = "PASS"

        audit_run = DigitalTwinAuditRun(
            tenant_id=tenant_id,
            twin_id=twin_id,
            snapshot_id=ctx.workspace.snapshot_id,
            business_configuration_version_id=ctx.workspace.business_configuration_version_id,
            policy_version_label=ctx.policy_version_label,
            overall_status=overall,
            total_invariants=len(evaluations),
            passed_count=passed_count,
            failed_count=failed_count,
            unverified_count=unverified_count,
            not_applicable_count=na_count,
            error_count=err_count,
            created_by_user_id=created_by_user_id,
        )
        session.add(audit_run)
        session.flush()

        result_records: list[InvariantResultRecord] = []
        finding_records: list[SimulationFindingRecord] = []

        for ev in evaluations:
            rec = InvariantResultRecord(
                tenant_id=tenant_id,
                audit_run_id=audit_run.id,
                twin_id=twin_id,
                invariant_id=ev.invariant_id,
                category=ev.category,
                status=ev.status,
                severity=ev.severity,
                expected=ev.expected,
                actual=ev.actual,
                policy_version=ev.policy_version,
                entity_references=ev.entity_references,
                evidence_references=ev.evidence_references,
                evaluated_at=ev.evaluated_at,
            )
            session.add(rec)
            session.flush()
            result_records.append(rec)

            if ev.status == "FAIL":
                finding = SimulationFindingRecord(
                    tenant_id=tenant_id,
                    audit_run_id=audit_run.id,
                    invariant_result_id=rec.id,
                    twin_id=twin_id,
                    invariant_id=ev.invariant_id,
                    category=ev.category,
                    severity=ev.severity,
                    finding_status="open",
                    title=f"{ev.invariant_id}: {ev.title}",
                    description=f"Expected: {ev.expected} Actual: {ev.actual}",
                    expected_result=ev.expected,
                    actual_result=ev.actual,
                    affected_entities=ev.entity_references,
                    evidence_trace_ids=ev.evidence_references,
                    reproduction_details={
                        "twin_id": str(twin_id),
                        "twin_name": ctx.workspace.name,
                        "seed": ctx.workspace.seed,
                        "baseline_hash": ctx.workspace.baseline_hash,
                        "snapshot_id": str(ctx.workspace.snapshot_id),
                        "business_configuration_version_id": str(
                            ctx.workspace.business_configuration_version_id
                        ),
                        "policy_version": ev.policy_version,
                        "trace_count": len(ctx.traces),
                    },
                    business_configuration_version_id=ctx.workspace.business_configuration_version_id,
                    snapshot_id=ctx.workspace.snapshot_id,
                )
                session.add(finding)
                finding_records.append(finding)

        session.flush()
        return AuditBundle(
            audit_run=audit_run,
            invariant_results=result_records,
            findings=finding_records,
        )
