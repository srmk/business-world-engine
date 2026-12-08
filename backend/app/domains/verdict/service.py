"""Deterministic launch-readiness Verdict Engine (zero Gemini dependency)."""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

import structlog

from backend.app.domains.safety.models import Finding
from backend.app.domains.safety.service import InvariantEvaluationResult
from backend.app.domains.simulation.modes import quantize_money

logger = structlog.get_logger(__name__)

VerdictCode = Literal["LAUNCH BLOCKED", "READY", "REQUIRES REVIEW"]
VerdictLabel = Literal["LAUNCH BLOCKED", "READY", "REQUIRES REVIEW"]
READINESS_POLICY_VERSION = "bwe-verdict-v1.0"


@dataclass(frozen=True)
class VerdictDecision:
    """Deterministic structured campaign verdict containing findings, checks, and risk summary."""

    simulation_id: uuid.UUID
    verdict: VerdictCode
    final_verdict: VerdictCode
    verdict_label: VerdictLabel
    policy_version: str
    total_findings: int
    critical_findings: int
    passed_checks: list[str]
    failed_checks: list[str]
    warning_checks: list[str]
    not_evaluated_checks: list[str]
    estimated_financial_exposure: Decimal
    risk_assumptions: list[str]
    reasons: list[str]
    channels_covered: list[str]
    blocking_findings_count: int
    unverified_invariants_count: int


class ReadinessVerdictService:
    """Computes LAUNCH BLOCKED, READY, or REQUIRES REVIEW purely deterministically."""

    def evaluate_verdict(
        self,
        *,
        simulation_id: uuid.UUID,
        total_shoppers: int,
        total_orders: int,
        channels_covered: list[str],
        invariant_results: list[InvariantEvaluationResult],
        findings: list[Finding],
        estimated_financial_exposure: Decimal = Decimal("0.00"),
        risk_assumptions: list[str] | None = None,
        execution_incomplete: bool = False,
    ) -> VerdictDecision:
        """Apply strict launch policy rules; Gemini must never decide the final verdict."""
        passed_checks = [r.check_code for r in invariant_results if r.status == "PASS"]
        failed_results = [r for r in invariant_results if r.status == "FAIL"]
        failed_checks = [r.check_code for r in failed_results]
        warning_checks = [r.check_code for r in invariant_results if r.status == "WARNING"]
        not_eval_checks = [r.check_code for r in invariant_results if r.status == "NOT_EVALUATED"]

        critical_failures = [
            r for r in failed_results if r.severity.upper() == "CRITICAL"
        ]
        non_critical_failures = [
            r for r in failed_results if r.severity.upper() != "CRITICAL"
        ]
        open_critical_findings = [
            f
            for f in findings
            if f.status == "open" and f.severity.upper() == "CRITICAL"
        ]
        open_blocking_findings = [f for f in findings if f.status == "open"]

        normalized_channels = sorted({c for c in channels_covered if c})
        reasons: list[str] = []
        verdict: VerdictCode

        # Rule 1: LAUNCH BLOCKED if at least one mandatory critical invariant fails
        if critical_failures or open_critical_findings:
            verdict = "LAUNCH BLOCKED"
            crit_codes = sorted({r.check_code for r in critical_failures})
            reasons.append(
                f"{len(critical_failures)} mandatory critical safety check(s) failed: "
                + ", ".join(crit_codes)
                + "."
            )
            if non_critical_failures:
                reasons.append(
                    f"Additionally, {len(non_critical_failures)} non-critical check(s) failed: "
                    + ", ".join(r.check_code for r in non_critical_failures)
                    + "."
                )
        # Rule 2: REQUIRES REVIEW on warnings, incomplete checks, or non-critical failures
        elif (
            execution_incomplete
            or total_orders == 0
            or non_critical_failures
            or warning_checks
            or not_eval_checks
            or open_blocking_findings
            or (total_shoppers >= 4 and len(normalized_channels) < 2)
        ):
            verdict = "REQUIRES REVIEW"
            if execution_incomplete:
                reasons.append("Simulation terminated early (cancelled or failed).")
            if total_orders == 0:
                reasons.append("Zero committed orders completed; full execution incomplete.")
            if non_critical_failures:
                reasons.append(
                    "Non-critical safety check failure(s) require manual review: "
                    + ", ".join(r.check_code for r in non_critical_failures)
                    + "."
                )
            if warning_checks:
                reasons.append(
                    "Unresolved warning(s) flagged: " + ", ".join(warning_checks) + "."
                )
            if not_eval_checks:
                reasons.append(
                    "Incomplete safety coverage (NOT_EVALUATED): "
                    + ", ".join(not_eval_checks)
                    + "."
                )
            if total_shoppers >= 4 and len(normalized_channels) < 2:
                reasons.append(
                    "Omnichannel coverage incomplete: both 'ecommerce' and 'physical_store' "
                    "must execute for launch approval."
                )
        # Rule 3: READY when all 4 mandatory invariants passed and no blocking findings remain
        elif len(passed_checks) == 4:
            verdict = "READY"
            reasons.append(
                f"All 4 mandatory safety checks passed cleanly across "
                f"channels ({', '.join(normalized_channels)}) and {total_orders} order(s) "
                "with zero blocking findings."
            )
        else:
            verdict = "REQUIRES REVIEW"
            reasons.append(
                f"Expected all 4 mandatory checks to pass, observed {len(passed_checks)}."
            )

        logger.info(
            "verdict.computed",
            simulation_id=str(simulation_id),
            final_verdict=verdict,
            total_findings=len(findings),
            critical_findings=len(open_critical_findings),
            passed_checks=len(passed_checks),
            failed_checks=len(failed_checks),
            policy_version=READINESS_POLICY_VERSION,
        )
        return VerdictDecision(
            simulation_id=simulation_id,
            verdict=verdict,
            final_verdict=verdict,
            verdict_label=verdict,
            policy_version=READINESS_POLICY_VERSION,
            total_findings=len(findings),
            critical_findings=len(open_critical_findings),
            passed_checks=passed_checks,
            failed_checks=failed_checks,
            warning_checks=warning_checks,
            not_evaluated_checks=not_eval_checks,
            estimated_financial_exposure=quantize_money(estimated_financial_exposure),
            risk_assumptions=list(risk_assumptions or []),
            reasons=reasons,
            channels_covered=normalized_channels,
            blocking_findings_count=len(open_blocking_findings),
            unverified_invariants_count=len(not_eval_checks),
        )
