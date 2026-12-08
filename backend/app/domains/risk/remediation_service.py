"""Approval history and deterministic remediation for simulation findings."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.domains.reporting.models import SimulationReport
from backend.app.domains.risk.models import AppliedFix
from backend.app.domains.risk.schemas import FixHistoryResponse
from backend.app.domains.safety.models import (
    Finding,
    InvariantCheckResult,
)
from backend.app.domains.simulation.models import ShopperSessionRecord, Simulation
from backend.app.domains.simulation.schemas import CreateSimulationRequest

FixDecision = Literal["approve", "reject"]

FIX_POLICIES: dict[str, dict[str, Any]] = {
    "CHECK_1_MINIMUM_PROFIT_MARGIN": {
        "fix_type": "minimum_margin_after_discounts",
        "description": (
            "Reject the completed discount combination when its final price violates the "
            "configured margin floor or falls below product cost."
        ),
        "patch_payload": {
            "simulation_mode": "FIXED",
            "promotion_policy": "enforce_margin_floor_after_all_discounts",
        },
    },
    "CHECK_2_INVENTORY_CONSISTENCY": {
        "fix_type": "atomic_shared_inventory_reservation",
        "description": (
            "Use atomic shared-inventory deduction so ecommerce and physical-store checkouts "
            "cannot commit the same stock unit."
        ),
        "patch_payload": {
            "simulation_mode": "FIXED",
            "inventory_policy": "atomic_shared_inventory_deduction",
        },
    },
    "CHECK_4_LOYALTY_POINTS_REVERSAL": {
        "fix_type": "loyalty_refund_reconciliation",
        "description": (
            "Reverse the applicable earned or redeemed loyalty points when a qualifying refund "
            "completes."
        ),
        "patch_payload": {
            "simulation_mode": "FIXED",
            "refund_policy": "reverse_loyalty_points_on_qualifying_refund",
        },
    },
}

_DECISION_STATUSES = {"approved", "rejected"}


@dataclass(frozen=True)
class RetestPlan:
    source: Simulation
    request: CreateSimulationRequest
    approved_fixes: list[AppliedFix]
    source_sessions: list[ShopperSessionRecord]


class RemediationService:
    """Persist reviewed fix decisions and prepare reproducible fixed-mode retests."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def decide(
        self,
        *,
        retailer_id: uuid.UUID,
        simulation_id: uuid.UUID,
        finding_id: uuid.UUID,
        decision: FixDecision,
        actor: str,
    ) -> FixHistoryResponse:
        simulation = await self._owned_simulation(retailer_id, simulation_id)
        finding = await self.session.scalar(
            select(Finding).where(
                Finding.id == finding_id,
                Finding.simulation_id == simulation.id,
                Finding.retailer_id == retailer_id,
            )
        )
        if finding is None:
            raise NotFoundError(message="Finding not found for this simulation.")

        check = await self.session.scalar(
            select(InvariantCheckResult).where(
                InvariantCheckResult.simulation_id == simulation.id,
                InvariantCheckResult.invariant_id == finding.invariant_id,
            )
        )
        if check is None or check.status != "FAIL":
            raise ConflictError(
                message="A remediation decision can only be recorded for a failed check.",
                code="FIX_NOT_APPLICABLE",
            )
        policy = FIX_POLICIES.get(check.check_code)
        if policy is None:
            raise ConflictError(
                message=(
                    "This finding has no supported automated remediation. Review the price "
                    "bounds and source data, then run a new simulation."
                ),
                code="FIX_UNSUPPORTED",
            )

        previous = list(
            (
                await self.session.scalars(
                    select(AppliedFix)
                    .where(AppliedFix.finding_id == finding.id)
                    .order_by(AppliedFix.applied_at.desc())
                )
            ).all()
        )
        latest_decision = next(
            (row for row in previous if row.verification_status in _DECISION_STATUSES),
            None,
        )
        requested_status = "approved" if decision == "approve" else "rejected"
        if latest_decision is not None:
            if latest_decision.verification_status == requested_status:
                return self._to_response(
                    latest_decision,
                    simulation.id,
                    check.check_code,
                    finding.title,
                )
            if latest_decision.verification_status == "approved":
                raise ConflictError(
                    message=(
                        "This fix was already approved and cannot be rejected after application."
                    ),
                    code="FIX_ALREADY_APPROVED",
                )

        row = AppliedFix(
            retailer_id=retailer_id,
            finding_id=finding.id,
            fix_type=str(policy["fix_type"]),
            description=str(policy["description"]),
            patch_payload=dict(policy["patch_payload"]),
            applied_by=actor[:120],
            verification_status=requested_status,
            applied_at=datetime.now(UTC),
        )
        self.session.add(row)
        await self.session.commit()
        await self.session.refresh(row)
        return self._to_response(row, simulation.id, check.check_code, finding.title)

    async def list_history(
        self, *, retailer_id: uuid.UUID, simulation_id: uuid.UUID
    ) -> list[FixHistoryResponse]:
        await self._owned_simulation(retailer_id, simulation_id)
        rows = list(
            (
                await self.session.execute(
                    select(AppliedFix, Finding, InvariantCheckResult.check_code)
                    .join(Finding, AppliedFix.finding_id == Finding.id)
                    .outerjoin(
                        InvariantCheckResult,
                        and_(
                            InvariantCheckResult.simulation_id == Finding.simulation_id,
                            InvariantCheckResult.invariant_id == Finding.invariant_id,
                        ),
                    )
                    .where(
                        Finding.retailer_id == retailer_id,
                        or_(
                            Finding.simulation_id == simulation_id,
                            AppliedFix.retest_simulation_id == simulation_id,
                        ),
                    )
                    .order_by(AppliedFix.applied_at.asc())
                )
            ).all()
        )
        reports: dict[uuid.UUID, SimulationReport | None] = {}
        changed = False
        for fix, finding, _ in rows:
            retest_id = fix.retest_simulation_id
            if retest_id is None or fix.verification_status != "applied":
                continue
            if retest_id not in reports:
                status = await self.session.scalar(
                    select(Simulation.status).where(Simulation.id == retest_id)
                )
                reports[retest_id] = (
                    await self.session.scalar(
                        select(SimulationReport).where(
                            SimulationReport.simulation_id == retest_id
                        )
                    )
                    if status == "COMPLETED"
                    else None
                )
            report = reports[retest_id]
            if report is None:
                continue
            outcome = next(
                (
                    item
                    for item in report.invariant_results
                    if item.get("invariant_id") == str(finding.invariant_id)
                ),
                None,
            )
            if outcome is None:
                continue
            fix.verification_status = (
                "verified_fixed"
                if outcome.get("status") == "PASS"
                else "verification_failed"
                if outcome.get("status") == "FAIL"
                else "unverified"
            )
            changed = True
        if changed:
            await self.session.commit()

        return [
            self._to_response(
                fix,
                finding.simulation_id,
                check_code or "UNKNOWN",
                finding.title,
            )
            for fix, finding, check_code in rows
        ]

    async def create_retest_plan(
        self, *, retailer_id: uuid.UUID, simulation_id: uuid.UUID
    ) -> RetestPlan:
        source = await self.session.scalar(
            select(Simulation)
            .options(selectinload(Simulation.sessions))
            .where(Simulation.id == simulation_id, Simulation.retailer_id == retailer_id)
        )
        if source is None:
            raise NotFoundError(message="Simulation not found.")
        if source.status != "COMPLETED":
            raise ConflictError(
                message="Only a completed simulation can be re-run with approved fixes.",
                code="SIMULATION_NOT_COMPLETED",
            )

        checks = list(
            (
                await self.session.scalars(
                    select(InvariantCheckResult).where(
                        InvariantCheckResult.simulation_id == source.id
                    )
                )
            ).all()
        )
        failed_codes = {check.check_code for check in checks if check.status == "FAIL"}
        if not failed_codes:
            raise ConflictError(
                message="This simulation has no failed checks requiring a remediation retest.",
                code="NO_FAILED_CHECKS",
            )

        finding_rows = list(
            (
                await self.session.execute(
                    select(Finding, InvariantCheckResult.check_code)
                    .join(
                        InvariantCheckResult,
                        and_(
                            InvariantCheckResult.simulation_id == Finding.simulation_id,
                            InvariantCheckResult.invariant_id == Finding.invariant_id,
                        ),
                    )
                    .where(
                        Finding.simulation_id == source.id,
                        InvariantCheckResult.status == "FAIL",
                    )
                )
            ).all()
        )
        finding_by_code = {check_code: finding for finding, check_code in finding_rows}

        approved_fixes: list[AppliedFix] = []
        for check_code in sorted(failed_codes):
            finding = finding_by_code.get(check_code)
            if finding is None or check_code not in FIX_POLICIES:
                raise ConflictError(
                    message=(
                        f"No supported approved fix is available for failed check "
                        f"'{check_code}'."
                    ),
                    code="FIX_NOT_APPROVED",
                )
            history = list(
                (
                    await self.session.scalars(
                        select(AppliedFix)
                        .where(AppliedFix.finding_id == finding.id)
                        .order_by(AppliedFix.applied_at.desc())
                    )
                ).all()
            )
            latest_decision = next(
                (row for row in history if row.verification_status in _DECISION_STATUSES),
                None,
            )
            if latest_decision is None or latest_decision.verification_status != "approved":
                raise ConflictError(
                    message=(
                        f"Approve the remediation for '{check_code}' before starting a retest."
                    ),
                    code="FIX_NOT_APPROVED",
                )
            approved_fixes.append(latest_decision)

        source_sessions = list(
            (
                await self.session.scalars(
                    select(ShopperSessionRecord)
                    .where(ShopperSessionRecord.simulation_id == source.id)
                    .order_by(ShopperSessionRecord.customer_id.asc())
                )
            ).all()
        )
        request = CreateSimulationRequest(
            campaign_id=str(source.campaign_id),
            name=f"{source.name} - Fixed retest",
            simulation_mode="FIXED",
            concurrency_level=source.concurrency_level,
            max_tool_calls_per_shopper=source.max_tool_calls_per_shopper,
            shopper_timeout_seconds=source.shopper_timeout_seconds,
            seed=source.seed,
            shopper_count=len(source_sessions),
            reset_sandbox_state=True,
            inject_price_anomaly=source.inject_price_anomaly,
            injected_anomaly_price=source.injected_anomaly_price,
            risk_assumptions=source.risk_assumptions or None,
        )
        return RetestPlan(
            source=source,
            request=request,
            approved_fixes=approved_fixes,
            source_sessions=source_sessions,
        )

    async def persist_retest_fixes(
        self,
        *,
        retailer_id: uuid.UUID,
        retest_simulation_id: uuid.UUID,
        approved_fixes: list[AppliedFix],
    ) -> None:
        for approved in approved_fixes:
            self.session.add(
                AppliedFix(
                    retailer_id=retailer_id,
                    finding_id=approved.finding_id,
                    retest_simulation_id=retest_simulation_id,
                    fix_type=approved.fix_type,
                    description=approved.description,
                    patch_payload=dict(approved.patch_payload),
                    applied_by=approved.applied_by,
                    verification_status="applied",
                    applied_at=datetime.now(UTC),
                )
            )
        await self.session.flush()

    async def _owned_simulation(
        self, retailer_id: uuid.UUID, simulation_id: uuid.UUID
    ) -> Simulation:
        simulation = await self.session.scalar(
            select(Simulation).where(
                Simulation.id == simulation_id,
                Simulation.retailer_id == retailer_id,
            )
        )
        if simulation is None:
            raise NotFoundError(message="Simulation not found.")
        return simulation

    @staticmethod
    def _to_response(
        fix: AppliedFix,
        source_simulation_id: uuid.UUID,
        check_code: str,
        finding_title: str,
    ) -> FixHistoryResponse:
        return FixHistoryResponse(
            id=fix.id,
            simulation_id=source_simulation_id,
            finding_id=fix.finding_id,
            finding_title=finding_title,
            check_code=check_code,
            retest_simulation_id=fix.retest_simulation_id,
            fix_type=fix.fix_type,
            description=fix.description,
            patch_payload=fix.patch_payload,
            applied_by=fix.applied_by,
            verification_status=fix.verification_status,
            applied_at=fix.applied_at,
        )
