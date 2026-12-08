"""Gemini explanation attachment and complete simulation report persistence service."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.service import GeminiIntelligenceService
from backend.app.core.config import Settings
from backend.app.core.exceptions import AIServiceError, NotFoundError
from backend.app.domains.agents.models import Shopper
from backend.app.domains.orders.models import Order
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.reporting.models import SimulationReport
from backend.app.domains.returns.models import Refund, ReturnRecord
from backend.app.domains.risk.service import FinancialRiskSummary
from backend.app.domains.safety.models import (
    BusinessInvariant,
    Finding,
    InvariantCheckResult,
)
from backend.app.domains.safety.service import InvariantEvaluationResult
from backend.app.domains.simulation.models import ShopperSessionRecord, Simulation
from backend.app.domains.verdict.service import VerdictDecision

logger = structlog.get_logger(__name__)


class SimulationReportingService:
    """Attaches Gemini root-cause/executive notes and persists SimulationReport records."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        ai_service: GeminiIntelligenceService | None = None,
    ) -> None:
        self.session = session
        self.ai_service = ai_service or GeminiIntelligenceService()
        fallback_cfg = GeminiConfig.from_settings(
            Settings(gemini_mode="deterministic_fallback", gemini_api_key=None)
        )
        self._fallback_ai = GeminiIntelligenceService(
            client=GeminiClient(fallback_cfg)
        )

    async def enrich_and_persist_report(
        self,
        *,
        sim: Simulation,
        invariant_results: list[InvariantEvaluationResult],
        findings: list[Finding],
        risk_summary: FinancialRiskSummary,
        verdict_decision: VerdictDecision,
        correlation_id: str,
    ) -> SimulationReport:
        """Step 11 & Step 13: generate Gemini explanations and store final SimulationReport."""
        invariant_by_id = {r.invariant_id: r for r in invariant_results}
        recommendations: list[dict[str, Any]] = []

        # Step 11a: Generate structured Gemini root-cause & recommendations per confirmed Finding
        for finding in findings:
            inv_res = invariant_by_id.get(finding.invariant_id)
            finding_ctx: dict[str, Any] = {
                "finding_id": str(finding.id),
                "invariant_code": inv_res.invariant_code if inv_res else "INVARIANT",
                "category": inv_res.category if inv_res else "omnichannel_retail",
                "severity": finding.severity,
                "title": finding.title,
                "expected_behavior": finding.expected_behavior,
                "actual_behavior": finding.actual_behavior,
                "affected_entities": finding.affected_entities[:5],
                "evidence_event_ids": finding.evidence_event_ids[:10],
            }
            try:
                root_cause, root_meta = await self.ai_service.explain_root_cause(
                    finding=finding_ctx,
                    correlation_id=correlation_id,
                )
            except AIServiceError as exc:
                logger.warning(
                    "reporting.root_cause_fallback",
                    finding_id=str(finding.id),
                    error=exc.message,
                )
                root_cause, root_meta = await self._fallback_ai.explain_root_cause(
                    finding=finding_ctx,
                    correlation_id=correlation_id,
                )
            try:
                corrective, rec_meta = await self.ai_service.generate_corrective_recommendation(
                    finding=finding_ctx,
                    root_cause=root_cause,
                    correlation_id=correlation_id,
                )
            except AIServiceError as exc:
                logger.warning(
                    "reporting.recommendation_fallback",
                    finding_id=str(finding.id),
                    error=exc.message,
                )
                corrective, rec_meta = (
                    await self._fallback_ai.generate_corrective_recommendation(
                        finding=finding_ctx,
                        root_cause=root_cause,
                        correlation_id=correlation_id,
                    )
                )
            finding.ai_explanation = {
                "root_cause": root_cause.model_dump(mode="json"),
                "recommendation": corrective.model_dump(mode="json"),
                "provider": root_meta.provider,
                "model": root_meta.model,
                "rec_provider": rec_meta.provider,
            }
            recommendations.append(
                {
                    "finding_id": str(finding.id),
                    "invariant_code": finding_ctx["invariant_code"],
                    **corrective.model_dump(mode="json"),
                }
            )

        # Gather objective counts from SQLite
        sessions = list(
            (
                await self.session.scalars(
                    select(ShopperSessionRecord).where(
                        ShopperSessionRecord.simulation_id == sim.id
                    )
                )
            ).all()
        )
        total_shoppers = len(sessions)
        completed_shoppers = sum(1 for s in sessions if s.status == "completed")
        total_orders = int(
            await self.session.scalar(
                select(func.count(Order.id)).where(Order.simulation_id == sim.id)
            )
            or 0
        )
        total_returns = int(
            await self.session.scalar(
                select(func.count(ReturnRecord.id)).where(ReturnRecord.simulation_id == sim.id)
            )
            or 0
        )
        total_refunds = int(
            await self.session.scalar(
                select(func.count(Refund.id)).where(Refund.simulation_id == sim.id)
            )
            or 0
        )

        # Step 11b: Generate executive summary preserving deterministic verdict & exposure
        summary_ctx: dict[str, Any] = {
            "simulation_id": str(sim.id),
            "simulation_mode": sim.simulation_mode,
            "verdict": verdict_decision.verdict_label,
            "estimated_exposure_inr": str(risk_summary.total_estimated_exposure_inr),
            "is_estimate": True,
            "findings_count": len(findings),
            "finding_titles": [f.title for f in findings],
            "total_orders": total_orders,
            "total_returns": total_returns,
            "channels_covered": verdict_decision.channels_covered,
        }
        try:
            exec_summary, exec_meta = await self.ai_service.generate_executive_summary(
                simulation_summary=summary_ctx,
                correlation_id=correlation_id,
            )
        except AIServiceError as exc:
            logger.warning(
                "reporting.executive_summary_fallback",
                simulation_id=str(sim.id),
                error=exc.message,
            )
            exec_summary, exec_meta = await self._fallback_ai.generate_executive_summary(
                simulation_summary=summary_ctx,
                correlation_id=correlation_id,
            )

        critical_cnt = sum(1 for f in findings if f.severity.lower() == "critical")
        high_cnt = sum(1 for f in findings if f.severity.lower() == "high")

        campaign = await self.session.get(Campaign, sim.campaign_id)
        serialized_invariants = [r.to_summary_dict() for r in invariant_results]

        report_payload: dict[str, Any] = {
            "simulation_id": str(sim.id),
            "campaign": {
                "id": str(sim.campaign_id),
                "code": campaign.code if campaign else None,
                "name": campaign.name if campaign else None,
            },
            "simulation_mode": sim.simulation_mode,
            "seed": sim.seed,
            "verdict": verdict_decision.final_verdict,
            "final_verdict": verdict_decision.final_verdict,
            "verdict_label": verdict_decision.verdict_label,
            "verdict_reasons": verdict_decision.reasons,
            "policy_version": verdict_decision.policy_version,
            "passed_checks": verdict_decision.passed_checks,
            "failed_checks": verdict_decision.failed_checks,
            "warning_checks": verdict_decision.warning_checks,
            "not_evaluated_checks": verdict_decision.not_evaluated_checks,
            "metrics": {
                "total_shoppers": total_shoppers,
                "completed_shoppers": completed_shoppers,
                "total_events": sim.total_events,
                "total_orders": total_orders,
                "total_returns": total_returns,
                "total_refunds": total_refunds,
                "channels_covered": verdict_decision.channels_covered,
            },
            "financial_risk": {
                "currency": risk_summary.currency,
                "total_estimated_exposure_inr": str(risk_summary.total_estimated_exposure_inr),
                "total_overlap_deduction_inr": str(risk_summary.total_overlap_deduction_inr),
                "is_estimate": True,
                "assumptions_config": risk_summary.assumptions_config.model_dump(mode="json"),
                "risk_assumptions": risk_summary.risk_assumptions,
                "calculation_breakdown": risk_summary.calculation_breakdown,
                "assessments": [
                    {
                        "id": str(a.id),
                        "finding_id": str(a.finding_id) if a.finding_id else None,
                        "estimated_exposure_amount": str(a.estimated_exposure_amount),
                        "affected_transaction_count": a.affected_transaction_count,
                        "estimated_affected_quantity": a.estimated_affected_quantity,
                        "per_transaction_impact_inr": str(a.per_transaction_impact_inr),
                        "estimated_campaign_volume": a.estimated_campaign_volume,
                        "overlap_deduction_inr": str(a.overlap_deduction_inr),
                        "is_estimate": a.is_estimate,
                        "formula": a.formula,
                        "assumptions": a.assumptions,
                        "uncertainty_level": a.uncertainty_level,
                        "verdict_recommendation": a.verdict_recommendation,
                    }
                    for a in risk_summary.assessments
                ],
            },
            "executive_summary_meta": {
                "provider": exec_meta.provider,
                "model": exec_meta.model,
            },
            "baseline_snapshot_summary": {
                "retailer_code": (sim.baseline_snapshot or {}).get("retailer", {}).get("code"),
                "skus_captured": len((sim.baseline_snapshot or {}).get("inventory", [])),
            },
        }

        existing = await self.session.scalar(
            select(SimulationReport).where(SimulationReport.simulation_id == sim.id)
        )
        now = datetime.now(UTC)
        if existing is not None:
            existing.verdict = verdict_decision.verdict
            existing.verdict_label = verdict_decision.verdict_label
            existing.verdict_reasons = verdict_decision.reasons
            existing.policy_version = verdict_decision.policy_version
            existing.total_shoppers = total_shoppers
            existing.completed_shoppers = completed_shoppers
            existing.total_events = sim.total_events
            existing.total_orders = total_orders
            existing.total_returns = total_returns
            existing.total_refunds = total_refunds
            existing.channels_covered = verdict_decision.channels_covered
            existing.invariant_results = serialized_invariants
            existing.findings_count = len(findings)
            existing.critical_findings_count = critical_cnt
            existing.high_findings_count = high_cnt
            existing.total_estimated_exposure_inr = risk_summary.total_estimated_exposure_inr
            existing.is_exposure_estimate = True
            existing.executive_summary = exec_summary.model_dump(mode="json")
            existing.recommendations = recommendations
            existing.report_payload = report_payload
            existing.generated_at = now
            report = existing
        else:
            report = SimulationReport(
                retailer_id=sim.retailer_id,
                simulation_id=sim.id,
                campaign_id=sim.campaign_id,
                simulation_mode=sim.simulation_mode,
                seed=sim.seed,
                verdict=verdict_decision.verdict,
                verdict_label=verdict_decision.verdict_label,
                verdict_reasons=verdict_decision.reasons,
                policy_version=verdict_decision.policy_version,
                total_shoppers=total_shoppers,
                completed_shoppers=completed_shoppers,
                total_events=sim.total_events,
                total_orders=total_orders,
                total_returns=total_returns,
                total_refunds=total_refunds,
                channels_covered=verdict_decision.channels_covered,
                invariant_results=serialized_invariants,
                findings_count=len(findings),
                critical_findings_count=critical_cnt,
                high_findings_count=high_cnt,
                total_estimated_exposure_inr=risk_summary.total_estimated_exposure_inr,
                is_exposure_estimate=True,
                executive_summary=exec_summary.model_dump(mode="json"),
                recommendations=recommendations,
                report_payload=report_payload,
                generated_at=now,
            )
            self.session.add(report)

        await self.session.flush()
        logger.info(
            "reporting.report_persisted",
            simulation_id=str(sim.id),
            report_id=str(report.id),
            verdict=report.verdict,
            findings_count=report.findings_count,
            exposure_inr=str(report.total_estimated_exposure_inr),
        )
        return report

    async def list_findings_for_simulation(
        self, simulation_id: uuid.UUID
    ) -> list[tuple[Finding, str]]:
        sim = await self.session.get(Simulation, simulation_id)
        if sim is None:
            raise NotFoundError(
                message=f"Simulation '{simulation_id}' not found.",
                code="SIMULATION_NOT_FOUND",
            )
        rows = list(
            (
                await self.session.execute(
                    select(Finding, BusinessInvariant.code)
                    .join(BusinessInvariant, Finding.invariant_id == BusinessInvariant.id)
                    .where(Finding.simulation_id == simulation_id)
                    .order_by(Finding.created_at.asc())
                )
            ).all()
        )
        return [(f, code) for f, code in rows]

    async def list_check_results_for_simulation(
        self, simulation_id: uuid.UUID
    ) -> list[InvariantCheckResult]:
        sim = await self.session.get(Simulation, simulation_id)
        if sim is None:
            raise NotFoundError(
                message=f"Simulation '{simulation_id}' not found.",
                code="SIMULATION_NOT_FOUND",
            )
        return list(
            (
                await self.session.scalars(
                    select(InvariantCheckResult)
                    .where(InvariantCheckResult.simulation_id == simulation_id)
                    .order_by(InvariantCheckResult.check_code.asc())
                )
            ).all()
        )

    async def list_shopper_activity(
        self, simulation_id: uuid.UUID
    ) -> list[tuple[ShopperSessionRecord, Shopper | None]]:
        sim = await self.session.get(Simulation, simulation_id)
        if sim is None:
            raise NotFoundError(
                message=f"Simulation '{simulation_id}' not found.",
                code="SIMULATION_NOT_FOUND",
            )
        rows = list(
            (
                await self.session.execute(
                    select(ShopperSessionRecord, Shopper)
                    .outerjoin(Shopper, ShopperSessionRecord.shopper_id == Shopper.id)
                    .where(ShopperSessionRecord.simulation_id == simulation_id)
                    .order_by(ShopperSessionRecord.customer_id.asc())
                )
            ).all()
        )
        return [(sess, shp) for sess, shp in rows]

    async def get_final_report(self, simulation_id: uuid.UUID) -> SimulationReport:
        sim = await self.session.get(Simulation, simulation_id)
        if sim is None:
            raise NotFoundError(
                message=f"Simulation '{simulation_id}' not found.",
                code="SIMULATION_NOT_FOUND",
            )
        report = await self.session.scalar(
            select(SimulationReport).where(SimulationReport.simulation_id == simulation_id)
        )
        if report is None:
            raise NotFoundError(
                message=(
                    f"Simulation '{simulation_id}' has no final report yet "
                    f"(current status: {sim.status})."
                ),
                code="SIMULATION_REPORT_NOT_READY",
            )
        return report


def quantize_zero() -> Decimal:
    return Decimal("0.00")
