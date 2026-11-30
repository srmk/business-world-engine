"""Deterministic launch readiness engine (never uses an LLM)."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import NotFoundError
from backend.app.modules.canonical_data.models import DigitalTwinSnapshot
from backend.app.modules.configurations.models import BusinessConfigurationVersion
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.readiness.models import ReadinessAssessment
from backend.app.modules.readiness.schemas import (
    ReadinessAssessmentResponse,
    ReadinessEvaluateRequest,
)
from backend.app.modules.simulations.models import (
    SimulationActorInstance,
    SimulationConfiguration,
    SimulationRun,
)
from backend.app.modules.tenants.repositories import AuditLogRepository
from simulation.digital_twin.models import TwinTraceEvent
from simulation.invariants.models import (
    DigitalTwinAuditRun,
    InvariantResultRecord,
    SimulationFindingRecord,
)
from simulation.transactions.policy import quantize_money


def _channel_type_for_code(channel_code: str) -> str:
    up = channel_code.upper()
    if "POS" in up or "STORE" in up:
        return "pos"
    if "MKT" in up or "MARKET" in up:
        return "marketplace"
    return "online"


class ReadinessService:
    """Computes deterministic, auditable READY / BLOCKED / INCONCLUSIVE launch gates."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.audit = AuditLogRepository(session)

    def list_assessments(
        self, auth: RequestAuthContext
    ) -> list[ReadinessAssessmentResponse]:
        rows = list(
            self.session.scalars(
                select(ReadinessAssessment)
                .where(ReadinessAssessment.tenant_id == auth.tenant_id)
                .order_by(ReadinessAssessment.assessed_at.desc())
            ).all()
        )
        return [ReadinessAssessmentResponse.model_validate(r) for r in rows]

    def get_assessment(
        self, auth: RequestAuthContext, assessment_id: uuid.UUID
    ) -> ReadinessAssessmentResponse:
        row = self.session.scalar(
            select(ReadinessAssessment).where(
                ReadinessAssessment.id == assessment_id,
                ReadinessAssessment.tenant_id == auth.tenant_id,
            )
        )
        if row is None:
            raise NotFoundError("Readiness assessment not found.")
        return ReadinessAssessmentResponse.model_validate(row)

    def evaluate(
        self, auth: RequestAuthContext, payload: ReadinessEvaluateRequest
    ) -> ReadinessAssessmentResponse:
        run = self.session.scalar(
            select(SimulationRun).where(
                SimulationRun.id == payload.simulation_run_id,
                SimulationRun.tenant_id == auth.tenant_id,
            )
        )
        if run is None:
            raise NotFoundError("Simulation run not found.")

        sim_cfg = self.session.scalar(
            select(SimulationConfiguration).where(
                SimulationConfiguration.id == run.simulation_configuration_id,
                SimulationConfiguration.tenant_id == auth.tenant_id,
            )
        )
        snapshot = self.session.scalar(
            select(DigitalTwinSnapshot).where(
                DigitalTwinSnapshot.id == run.snapshot_id,
                DigitalTwinSnapshot.tenant_id == auth.tenant_id,
            )
        )
        cfg_ver = self.session.scalar(
            select(BusinessConfigurationVersion).where(
                BusinessConfigurationVersion.id == run.business_configuration_version_id,
                BusinessConfigurationVersion.tenant_id == auth.tenant_id,
            )
        )
        if sim_cfg is None or snapshot is None or cfg_ver is None:
            raise NotFoundError("Pinned simulation inputs not found.")

        policy_label = f"v{cfg_ver.version_number}:{cfg_ver.content_hash[:10]}"

        # Gather findings for this run (or its twin)
        findings = list(
            self.session.scalars(
                select(SimulationFindingRecord).where(
                    SimulationFindingRecord.tenant_id == auth.tenant_id,
                    SimulationFindingRecord.simulation_run_id == run.id,
                )
            ).all()
        )
        open_findings = [
            f for f in findings if f.finding_status in {"open", "acknowledged"}
        ]
        blocking_findings = [
            f
            for f in open_findings
            if f.severity in {"critical", "high", "medium"}
        ]
        blocking_ids = [str(f.id) for f in blocking_findings]

        # Also check audit_run directly in case a FAIL invariant was not resolved
        audit_run = (
            self.session.get(DigitalTwinAuditRun, run.audit_run_id)
            if run.audit_run_id
            else None
        )
        invariant_rows = (
            list(
                self.session.scalars(
                    select(InvariantResultRecord).where(
                        InvariantResultRecord.audit_run_id == audit_run.id,
                        InvariantResultRecord.tenant_id == auth.tenant_id,
                    )
                ).all()
            )
            if audit_run is not None
            else []
        )
        unresolved_failed_invariants = [
            r
            for r in invariant_rows
            if r.status == "FAIL"
            and any(
                f.invariant_result_id == r.id and f.finding_status in {"open", "acknowledged"}
                for f in findings
            )
        ]

        # Collect inconclusive reasons strictly from data quality, run completion, and coverage
        inconclusive_reasons: list[str] = []
        if run.status != "completed" or audit_run is None:
            inconclusive_reasons.append(
                f"Simulation run status is '{run.status}'; completed run with audit is required."
            )
        if run.failed_journeys > 0:
            inconclusive_reasons.append(
                f"{run.failed_journeys} virtual journey(s) failed during execution."
            )
        if run.transaction_count == 0:
            inconclusive_reasons.append(
                "Zero simulated transactions executed; no failures does not prove readiness."
            )
        if snapshot.status == "incomplete":
            inconclusive_reasons.append(
                "Digital Twin snapshot status is 'incomplete' (missing core retail domains)."
            )
        if int(snapshot.data_quality_summary.get("referential_issue_count", 0)) > 0:
            inconclusive_reasons.append(
                "Digital Twin snapshot contains unresolved referential integrity issues."
            )
        if len(snapshot.temporal_warnings) > 0:
            inconclusive_reasons.append(
                "Digital Twin snapshot contains temporal mismatch warnings across domains."
            )
        if audit_run is not None and (
            audit_run.unverified_count > 0 or audit_run.error_count > 0
        ):
            unverified_ids = [
                r.invariant_id
                for r in invariant_rows
                if r.status in {"UNVERIFIED", "ERROR"}
            ]
            inconclusive_reasons.append(
                f"Mandatory check(s) could not be verified due to missing data: "
                f"{', '.join(unverified_ids)}."
            )

        # Channel & scenario coverage checks
        actors = list(
            self.session.scalars(
                select(SimulationActorInstance).where(
                    SimulationActorInstance.simulation_run_id == run.id,
                    SimulationActorInstance.tenant_id == auth.tenant_id,
                )
            ).all()
        )
        executed_scenarios = {
            str(a.scenario_id) for a in actors if a.status == "completed"
        }
        missing_scenarios = [
            sid for sid in sim_cfg.scenario_ids if sid not in executed_scenarios
        ]
        if missing_scenarios:
            inconclusive_reasons.append(
                f"Selected scenario(s) lacked completed coverage: {', '.join(missing_scenarios)}."
            )

        executed_channel_types = {a.channel_type for a in actors if a.status == "completed"}
        if run.twin_id is not None:
            trace_channels = {
                ch.upper()
                for ch in self.session.scalars(
                    select(TwinTraceEvent.channel_code).where(
                        TwinTraceEvent.twin_id == run.twin_id,
                        TwinTraceEvent.tenant_id == auth.tenant_id,
                    )
                ).all()
            }
        else:
            trace_channels = set()

        missing_channels = [
            ch
            for ch in sim_cfg.channel_codes
            if ch.upper() not in trace_channels
            and _channel_type_for_code(ch) not in executed_channel_types
        ]
        if missing_channels:
            inconclusive_reasons.append(
                f"Configured channel(s) were not exercised in simulation: "
                f"{', '.join(missing_channels)}."
            )

        # Deterministic decision gate (BLOCKED > INCONCLUSIVE > READY)
        if blocking_ids or unresolved_failed_invariants:
            decision = "BLOCKED"
        elif inconclusive_reasons:
            decision = "INCONCLUSIVE"
        else:
            decision = "READY"

        # Aggregate financial exposure estimates transparently
        total_est = Decimal("0.00")
        currency = "USD"
        for f in open_findings:
            exp = f.financial_exposure or {}
            if exp.get("estimated_amount"):
                total_est += Decimal(str(exp["estimated_amount"]))
            if exp.get("currency"):
                currency = str(exp["currency"])

        coverage_summary: dict[str, Any] = {
            "total_journeys": run.total_journeys,
            "completed_journeys": run.completed_journeys,
            "failed_journeys": run.failed_journeys,
            "transaction_count": run.transaction_count,
            "configured_channels": sim_cfg.channel_codes,
            "missing_channels": missing_channels,
            "configured_scenarios": sim_cfg.scenario_ids,
            "missing_scenarios": missing_scenarios,
            "invariant_passed_count": audit_run.passed_count if audit_run else 0,
            "invariant_failed_count": audit_run.failed_count if audit_run else 0,
            "invariant_unverified_count": audit_run.unverified_count if audit_run else 0,
        }
        data_quality_summary: dict[str, Any] = {
            "snapshot_id": str(snapshot.id),
            "snapshot_status": snapshot.status,
            "temporal_warning_count": len(snapshot.temporal_warnings),
            "referential_issue_count": int(
                snapshot.data_quality_summary.get("referential_issue_count", 0)
            ),
        }
        exposure_summary: dict[str, Any] = {
            "is_estimate": True,
            "disclaimer": "Estimated simulated exposure only; not actual realized loss.",
            "currency": currency,
            "total_estimated_exposure": str(quantize_money(total_est)),
            "open_finding_count": len(open_findings),
        }

        assessment = ReadinessAssessment(
            tenant_id=auth.tenant_id,
            simulation_run_id=run.id,
            campaign_version_id=run.campaign_version_id,
            snapshot_id=run.snapshot_id,
            business_configuration_version_id=run.business_configuration_version_id,
            decision=decision,
            policy_version=policy_label,
            blocking_finding_ids=blocking_ids,
            inconclusive_reasons=inconclusive_reasons,
            coverage_summary=coverage_summary,
            data_quality_summary=data_quality_summary,
            financial_exposure_summary=exposure_summary,
            assessed_by_user_id=auth.user_id,
        )
        self.session.add(assessment)
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="readiness.evaluated",
            resource_type="readiness_assessment",
            resource_id=str(assessment.id),
            correlation_id=auth.correlation_id,
            details={"decision": decision, "simulation_run_id": str(run.id)},
        )
        self.session.commit()
        return ReadinessAssessmentResponse.model_validate(assessment)
