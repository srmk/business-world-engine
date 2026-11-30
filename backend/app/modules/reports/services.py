"""Application service for BI dashboard analytics, 11-section reports, and exports."""

import hashlib
import json
import uuid
from collections import Counter
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.infrastructure.db.base import utc_now
from backend.app.infrastructure.storage.local import LocalObjectStorage
from backend.app.modules.campaigns.models import Campaign, CampaignVersion
from backend.app.modules.canonical_data.models import DigitalTwinSnapshot
from backend.app.modules.configurations.models import BusinessConfigurationVersion
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.readiness.models import ReadinessAssessment
from backend.app.modules.readiness.schemas import ReadinessEvaluateRequest
from backend.app.modules.readiness.service import ReadinessService
from backend.app.modules.reports.exporters import export_report_to_csv, export_report_to_pdf
from backend.app.modules.reports.models import ReportArtifact, ReportRecord
from backend.app.modules.reports.schemas import (
    BIDashboardResponse,
    DashboardCampaignHistoryItem,
    DashboardVersionTrendItem,
    ReportArtifactResponse,
    ReportCreateRequest,
    ReportDetailResponse,
    ReportExportRequest,
    ReportSummaryResponse,
)
from backend.app.modules.simulations.models import (
    SimulationActorInstance,
    SimulationConfiguration,
    SimulationRun,
)
from backend.app.modules.tenants.repositories import AuditLogRepository
from simulation.digital_twin.models import TwinTraceEvent
from simulation.invariants.models import (
    FindingHistoryRecord,
    InvariantResultRecord,
    SimulationFindingRecord,
)
from simulation.transactions.policy import quantize_money


class ReportsService:
    """Builds BI analytics, immutable evidence reports, and tenant-isolated exports."""

    def __init__(self, session: Session, storage: LocalObjectStorage | None = None) -> None:
        self.session = session
        self.storage = storage
        self.audit = AuditLogRepository(session)

    def get_dashboard(self, auth: RequestAuthContext) -> BIDashboardResponse:
        """Compute tenant BI dashboard strictly from persisted simulation/finding records."""
        runs = list(
            self.session.scalars(
                select(SimulationRun)
                .where(SimulationRun.tenant_id == auth.tenant_id)
                .order_by(SimulationRun.created_at.desc())
            ).all()
        )
        assessments = list(
            self.session.scalars(
                select(ReadinessAssessment)
                .where(ReadinessAssessment.tenant_id == auth.tenant_id)
                .order_by(ReadinessAssessment.assessed_at.desc())
            ).all()
        )
        findings = list(
            self.session.scalars(
                select(SimulationFindingRecord).where(
                    SimulationFindingRecord.tenant_id == auth.tenant_id
                )
            ).all()
        )
        configs = {
            c.id: c
            for c in self.session.scalars(
                select(SimulationConfiguration).where(
                    SimulationConfiguration.tenant_id == auth.tenant_id
                )
            ).all()
        }
        campaigns = {
            c.id: c
            for c in self.session.scalars(
                select(Campaign).where(Campaign.tenant_id == auth.tenant_id)
            ).all()
        }
        camp_versions = {
            cv.id: cv
            for cv in self.session.scalars(
                select(CampaignVersion).where(CampaignVersion.tenant_id == auth.tenant_id)
            ).all()
        }

        latest_by_run: dict[uuid.UUID, ReadinessAssessment] = {}
        for ass in assessments:
            if ass.simulation_run_id not in latest_by_run:
                latest_by_run[ass.simulation_run_id] = ass

        latest_readiness: dict[str, Any] | None = None
        if assessments:
            top = assessments[0]
            latest_readiness = {
                "assessment_id": str(top.id),
                "simulation_run_id": str(top.simulation_run_id),
                "decision": top.decision,
                "policy_version": top.policy_version,
                "blocking_count": len(top.blocking_finding_ids),
                "inconclusive_reasons": top.inconclusive_reasons,
                "assessed_at": top.assessed_at.isoformat(),
            }

        severity_counts = Counter(f.severity for f in findings)
        channel_counts: Counter[str] = Counter()
        store_counts: Counter[str] = Counter()
        for f in findings:
            for ent in f.affected_entities:
                if ent.get("channel_code"):
                    channel_counts[str(ent["channel_code"]).upper()] += 1
                if ent.get("location_code"):
                    store_counts[str(ent["location_code"]).upper()] += 1
            sim_cfg = configs.get(
                next(
                    (
                        r.simulation_configuration_id
                        for r in runs
                        if r.id == f.simulation_run_id
                    ),
                    uuid.UUID(int=0),
                )
            )
            if sim_cfg is not None and not any(
                ent.get("channel_code") or ent.get("location_code")
                for ent in f.affected_entities
            ):
                for ch in sim_cfg.channel_codes:
                    channel_counts[ch] += 1
                for loc in sim_cfg.location_codes:
                    store_counts[loc] += 1

        total_exposure = Decimal("0.00")
        supported_exposure_count = 0
        missing_exposure_count = 0
        currency = "USD"
        for f in findings:
            if f.financial_exposure and f.financial_exposure.get("estimated_amount"):
                total_exposure += Decimal(str(f.financial_exposure["estimated_amount"]))
                currency = str(f.financial_exposure.get("currency", currency))
                supported_exposure_count += 1
            else:
                missing_exposure_count += 1

        history_items: list[DashboardCampaignHistoryItem] = []
        trend_buckets: dict[tuple[uuid.UUID, uuid.UUID], dict[str, Any]] = {}

        for r in runs:
            sim_cfg = configs.get(r.simulation_configuration_id)
            cv = camp_versions.get(r.campaign_version_id)
            camp = campaigns.get(cv.campaign_id) if cv else None
            camp_name = (
                camp.name
                if camp is not None
                else (sim_cfg.name if sim_cfg is not None else "Simulation Campaign")
            )
            run_assessment = latest_by_run.get(r.id)
            history_items.append(
                DashboardCampaignHistoryItem(
                    simulation_run_id=r.id,
                    campaign_name=camp_name,
                    campaign_version_id=r.campaign_version_id,
                    business_configuration_version_id=r.business_configuration_version_id,
                    status=r.status,
                    readiness_decision=run_assessment.decision if run_assessment else None,
                    total_journeys=r.total_journeys,
                    completed_journeys=r.completed_journeys,
                    failed_journeys=r.failed_journeys,
                    transaction_count=r.transaction_count,
                    invariant_passed_count=r.invariant_passed_count,
                    invariant_failed_count=r.invariant_failed_count,
                    invariant_unverified_count=r.invariant_unverified_count,
                    created_at=r.created_at,
                )
            )
            key = (r.campaign_version_id, r.business_configuration_version_id)
            bucket = trend_buckets.setdefault(
                key,
                {
                    "run_count": 0,
                    "total_transactions": 0,
                    "total_failed_invariants": 0,
                    "open_findings": 0,
                    "latest_decision": run_assessment.decision if run_assessment else None,
                },
            )
            bucket["run_count"] += 1
            bucket["total_transactions"] += r.transaction_count
            bucket["total_failed_invariants"] += r.invariant_failed_count
            if bucket["latest_decision"] is None and run_assessment is not None:
                bucket["latest_decision"] = run_assessment.decision

        for f in findings:
            if f.campaign_version_id:
                k = (f.campaign_version_id, f.business_configuration_version_id)
                if k in trend_buckets and f.finding_status in {"open", "acknowledged"}:
                    trend_buckets[k]["open_findings"] += 1

        trends = [
            DashboardVersionTrendItem(
                campaign_version_id=cv_id,
                business_configuration_version_id=cfg_id,
                run_count=vals["run_count"],
                total_transactions=vals["total_transactions"],
                total_failed_invariants=vals["total_failed_invariants"],
                open_findings=vals["open_findings"],
                latest_decision=vals["latest_decision"],
            )
            for (cv_id, cfg_id), vals in trend_buckets.items()
        ]

        return BIDashboardResponse(
            tenant_id=auth.tenant_id,
            latest_readiness=latest_readiness,
            total_runs=len(runs),
            total_journeys=sum(r.total_journeys for r in runs),
            total_transactions=sum(r.transaction_count for r in runs),
            succeeded_transactions=sum(r.succeeded_transactions for r in runs),
            rejected_transactions=sum(r.rejected_transactions for r in runs),
            invariant_coverage={
                "passed": sum(r.invariant_passed_count for r in runs),
                "failed": sum(r.invariant_failed_count for r in runs),
                "unverified": sum(r.invariant_unverified_count for r in runs),
            },
            findings_by_severity=dict(severity_counts),
            affected_channels=dict(channel_counts),
            affected_stores=dict(store_counts),
            estimated_exposure={
                "is_estimate": True,
                "disclaimer": "Estimated simulated exposure only; not actual realized loss.",
                "currency": currency,
                "total_estimated_exposure": str(quantize_money(total_exposure)),
                "supported_findings": supported_exposure_count,
                "missing_exposure_findings": missing_exposure_count,
            },
            campaign_history=history_items,
            version_trends=trends,
        )

    def list_reports(self, auth: RequestAuthContext) -> list[ReportSummaryResponse]:
        rows = list(
            self.session.scalars(
                select(ReportRecord)
                .where(ReportRecord.tenant_id == auth.tenant_id)
                .order_by(ReportRecord.created_at.desc())
            ).all()
        )
        return [ReportSummaryResponse.model_validate(r) for r in rows]

    def get_report_detail(
        self, auth: RequestAuthContext, report_id: uuid.UUID
    ) -> ReportDetailResponse:
        rep = self.session.scalar(
            select(ReportRecord).where(
                ReportRecord.id == report_id,
                ReportRecord.tenant_id == auth.tenant_id,
            )
        )
        if rep is None:
            raise NotFoundError("Report not found.")
        artifacts = list(
            self.session.scalars(
                select(ReportArtifact)
                .where(
                    ReportArtifact.report_id == rep.id,
                    ReportArtifact.tenant_id == auth.tenant_id,
                )
                .order_by(ReportArtifact.created_at.desc())
            ).all()
        )
        base = ReportSummaryResponse.model_validate(rep)
        return ReportDetailResponse(
            **base.model_dump(),
            report_payload=rep.report_payload,
            artifacts=[ReportArtifactResponse.model_validate(a) for a in artifacts],
        )

    def generate_report(
        self, auth: RequestAuthContext, payload: ReportCreateRequest
    ) -> ReportDetailResponse:
        """Assemble an immutable 11-section report strictly from stored simulation evidence."""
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
        snapshot = self.session.get(DigitalTwinSnapshot, run.snapshot_id)
        cfg_ver = self.session.get(
            BusinessConfigurationVersion, run.business_configuration_version_id
        )
        camp_ver = self.session.get(CampaignVersion, run.campaign_version_id)
        if sim_cfg is None or snapshot is None or cfg_ver is None or camp_ver is None:
            raise NotFoundError("Pinned simulation evidence records are incomplete.")

        camp = self.session.get(Campaign, camp_ver.campaign_id)
        campaign_name = camp.name if camp else sim_cfg.name

        # Use latest readiness assessment for this run, or evaluate deterministically once
        assessment = self.session.scalar(
            select(ReadinessAssessment)
            .where(
                ReadinessAssessment.simulation_run_id == run.id,
                ReadinessAssessment.tenant_id == auth.tenant_id,
            )
            .order_by(ReadinessAssessment.assessed_at.desc())
        )
        if assessment is None:
            evaluated = ReadinessService(self.session).evaluate(
                auth, ReadinessEvaluateRequest(simulation_run_id=run.id)
            )
            assessment = self.session.get(ReadinessAssessment, evaluated.id)

        actors = list(
            self.session.scalars(
                select(SimulationActorInstance)
                .where(
                    SimulationActorInstance.simulation_run_id == run.id,
                    SimulationActorInstance.tenant_id == auth.tenant_id,
                )
                .order_by(SimulationActorInstance.journey_index.asc())
            ).all()
        )
        findings = list(
            self.session.scalars(
                select(SimulationFindingRecord)
                .where(
                    SimulationFindingRecord.simulation_run_id == run.id,
                    SimulationFindingRecord.tenant_id == auth.tenant_id,
                )
                .order_by(SimulationFindingRecord.created_at.asc())
            ).all()
        )
        invariants = (
            list(
                self.session.scalars(
                    select(InvariantResultRecord).where(
                        InvariantResultRecord.audit_run_id == run.audit_run_id,
                        InvariantResultRecord.tenant_id == auth.tenant_id,
                    )
                ).all()
            )
            if run.audit_run_id
            else []
        )
        traces = (
            list(
                self.session.scalars(
                    select(TwinTraceEvent)
                    .where(
                        TwinTraceEvent.twin_id == run.twin_id,
                        TwinTraceEvent.tenant_id == auth.tenant_id,
                    )
                    .order_by(TwinTraceEvent.created_at.asc())
                    .limit(200)
                ).all()
            )
            if run.twin_id
            else []
        )
        finding_ids = [f.id for f in findings]
        history_rows = (
            list(
                self.session.scalars(
                    select(FindingHistoryRecord)
                    .where(
                        FindingHistoryRecord.tenant_id == auth.tenant_id,
                        FindingHistoryRecord.finding_id.in_(finding_ids),
                    )
                    .order_by(FindingHistoryRecord.created_at.asc())
                ).all()
            )
            if finding_ids
            else []
        )

        # Build all 11 required report sections strictly from stored records
        limitations: list[str] = []
        if snapshot.temporal_warnings:
            limitations.append(
                f"Snapshot carried {len(snapshot.temporal_warnings)} temporal warning(s)."
            )
        if run.invariant_unverified_count > 0:
            limitations.append(
                f"{run.invariant_unverified_count} invariant(s) could not be verified due to "
                "missing data."
            )
        if assessment and assessment.coverage_summary.get("missing_channels"):
            limitations.append(
                "Missing channel coverage: "
                + ", ".join(assessment.coverage_summary["missing_channels"])
            )

        ai_explanations: list[dict[str, Any]] = []
        recommended_actions: list[str] = []
        total_exp = Decimal("0.00")
        exp_assumptions: list[str] = []
        exp_currency = snapshot.currency_assumptions or "USD"

        for f in findings:
            if f.ai_explanation:
                ai_explanations.append(
                    {
                        "finding_id": str(f.id),
                        "invariant_id": f.invariant_id,
                        **f.ai_explanation,
                    }
                )
                recommended_actions.extend(f.ai_explanation.get("remediation_options", []))
            else:
                recommended_actions.append(
                    f"Investigate {f.invariant_id} failure and verify policy settings in a new "
                    "configuration version."
                )
            if f.financial_exposure and f.financial_exposure.get("estimated_amount"):
                total_exp += Decimal(str(f.financial_exposure["estimated_amount"]))
                exp_currency = str(f.financial_exposure.get("currency", exp_currency))
                exp_assumptions.extend(f.financial_exposure.get("assumptions", []))

        if not recommended_actions and assessment and assessment.inconclusive_reasons:
            recommended_actions.extend(
                [f"Resolve inconclusive gap: {r}" for r in assessment.inconclusive_reasons]
            )
        if not recommended_actions:
            recommended_actions.append(
                "All evaluated checks passed with full coverage; proceed with standard release "
                "sign-off."
            )

        decision = assessment.decision if assessment else "INCONCLUSIVE"
        verdict = (
            "Cleared for launch under verified configuration and snapshot."
            if decision == "READY"
            else (
                "Blocked by confirmed business-rule violations."
                if decision == "BLOCKED"
                else "Inconclusive due to missing data, unverified checks, or coverage gaps."
            )
        )

        report_payload: dict[str, Any] = {
            "generated_at": utc_now().isoformat(),
            "executive_summary": {
                "campaign_name": campaign_name,
                "simulation_run_id": str(run.id),
                "run_status": run.status,
                "decision": decision,
                "verdict": verdict,
                "total_journeys": run.total_journeys,
                "completed_journeys": run.completed_journeys,
                "failed_journeys": run.failed_journeys,
                "transaction_count": run.transaction_count,
                "finding_count": len(findings),
            },
            "readiness_decision": {
                "assessment_id": str(assessment.id) if assessment else None,
                "decision": decision,
                "policy_version": assessment.policy_version if assessment else "N/A",
                "blocking_finding_ids": assessment.blocking_finding_ids if assessment else [],
                "inconclusive_reasons": assessment.inconclusive_reasons if assessment else [],
            },
            "snapshot_and_configuration_versions": {
                "snapshot_id": str(snapshot.id),
                "snapshot_name": snapshot.name,
                "snapshot_status": snapshot.status,
                "snapshot_content_hash": snapshot.content_hash,
                "business_configuration_version_id": str(cfg_ver.id),
                "business_configuration_version_number": cfg_ver.version_number,
                "business_configuration_hash": cfg_ver.content_hash,
                "campaign_version_id": str(camp_ver.id),
                "campaign_version_number": camp_ver.version_number,
                "campaign_version_hash": camp_ver.content_hash,
                "seed": run.seed,
            },
            "test_coverage_and_limitations": {
                **(assessment.coverage_summary if assessment else {}),
                "invariant_results": [
                    {
                        "invariant_id": inv.invariant_id,
                        "status": inv.status,
                        "severity": inv.severity,
                        "actual": inv.actual,
                    }
                    for inv in invariants
                ],
                "limitations": limitations,
            },
            "scenario_execution_results": [
                {
                    "actor_id": str(a.id),
                    "scenario_id": str(a.scenario_id),
                    "actor_key": a.actor_key,
                    "channel_type": a.channel_type,
                    "location_code": a.location_code,
                    "status": a.status,
                    "steps_completed": a.steps_completed,
                    "total_steps": a.total_steps,
                    "error_message": a.error_message,
                }
                for a in actors
            ],
            "confirmed_findings": [
                {
                    "id": str(f.id),
                    "invariant_id": f.invariant_id,
                    "category": f.category,
                    "severity": f.severity,
                    "finding_status": f.finding_status,
                    "novelty_label": f.novelty_label,
                    "title": f.title,
                    "expected_result": f.expected_result,
                    "actual_result": f.actual_result,
                    "affected_entities": f.affected_entities,
                    "evidence_trace_ids": f.evidence_trace_ids,
                    "reproduction_details": f.reproduction_details,
                    "financial_exposure": f.financial_exposure,
                }
                for f in findings
            ],
            "evidence_and_transaction_traces": [
                {
                    "id": str(tr.id),
                    "actor_key": tr.actor_key,
                    "channel_code": tr.channel_code,
                    "command_name": tr.command_name,
                    "result_status": tr.result_status,
                    "error_code": tr.error_code,
                    "correlation_id": tr.correlation_id,
                    "created_at": tr.created_at.isoformat(),
                }
                for tr in traces
            ],
            "ai_root_cause_explanations": ai_explanations,
            "estimated_exposure_with_assumptions": {
                "is_estimate": True,
                "disclaimer": "Estimated simulated exposure only; not actual realized loss.",
                "currency": exp_currency,
                "total_estimated_exposure": str(quantize_money(total_exp)),
                "time_horizon": "Simulated test window only (non-extrapolated)",
                "assumptions": list(dict.fromkeys(exp_assumptions)),
            },
            "recommended_corrective_actions": list(dict.fromkeys(recommended_actions)),
            "retest_history": [
                {
                    "id": str(h.id),
                    "finding_id": str(h.finding_id),
                    "event_type": h.event_type,
                    "previous_status": h.previous_status,
                    "new_status": h.new_status,
                    "note": h.note,
                    "created_at": h.created_at.isoformat(),
                }
                for h in history_rows
            ],
        }

        # Deterministic hash excluding generated_at timestamp
        hash_basis = {k: v for k, v in report_payload.items() if k != "generated_at"}
        report_hash = hashlib.sha256(
            json.dumps(hash_basis, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        title = payload.title.strip() if payload.title else f"{campaign_name} Verification Report"
        rep = ReportRecord(
            tenant_id=auth.tenant_id,
            simulation_run_id=run.id,
            readiness_assessment_id=assessment.id if assessment else None,
            campaign_version_id=run.campaign_version_id,
            snapshot_id=run.snapshot_id,
            business_configuration_version_id=run.business_configuration_version_id,
            title=title,
            report_hash=report_hash,
            report_payload=report_payload,
            created_by_user_id=auth.user_id,
        )
        self.session.add(rep)
        self.session.flush()

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="report.generated",
            resource_type="report",
            resource_id=str(rep.id),
            correlation_id=auth.correlation_id,
            details={"simulation_run_id": str(run.id), "report_hash": report_hash},
        )
        self.session.commit()
        return self.get_report_detail(auth, rep.id)

    def export_report(
        self,
        auth: RequestAuthContext,
        report_id: uuid.UUID,
        payload: ReportExportRequest,
    ) -> ReportArtifactResponse:
        if self.storage is None:
            raise ConflictError("Object storage is not configured for exports.")
        rep = self.session.scalar(
            select(ReportRecord).where(
                ReportRecord.id == report_id,
                ReportRecord.tenant_id == auth.tenant_id,
            )
        )
        if rep is None:
            raise NotFoundError("Report not found.")

        if payload.format == "pdf":
            raw_bytes = export_report_to_pdf(rep.title, rep.report_payload)
            content_type = "application/pdf"
            ext = "pdf"
        else:
            raw_bytes = export_report_to_csv(rep.title, rep.report_payload)
            content_type = "text/csv; charset=utf-8"
            ext = "csv"

        filename = f"report-{str(rep.id)[:8]}.{ext}"
        storage_key, sha256 = self.storage.put_report_artifact(
            auth.tenant_id, rep.id, filename, raw_bytes
        )
        artifact = ReportArtifact(
            tenant_id=auth.tenant_id,
            report_id=rep.id,
            format=payload.format,
            filename=filename,
            content_type=content_type,
            storage_key=storage_key,
            content_sha256=sha256,
            byte_size=len(raw_bytes),
            created_by_user_id=auth.user_id,
        )
        self.session.add(artifact)
        self.session.flush()
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="report.exported",
            resource_type="report_artifact",
            resource_id=str(artifact.id),
            correlation_id=auth.correlation_id,
            details={"format": payload.format, "sha256": sha256},
        )
        self.session.commit()
        return ReportArtifactResponse.model_validate(artifact)

    def download_artifact(
        self,
        auth: RequestAuthContext,
        report_id: uuid.UUID,
        artifact_id: uuid.UUID,
    ) -> tuple[ReportArtifact, bytes]:
        if self.storage is None:
            raise ConflictError("Object storage is not configured.")
        artifact = self.session.scalar(
            select(ReportArtifact).where(
                ReportArtifact.id == artifact_id,
                ReportArtifact.report_id == report_id,
                ReportArtifact.tenant_id == auth.tenant_id,
            )
        )
        if artifact is None:
            raise NotFoundError("Report artifact not found.")
        raw_bytes = self.storage.read_bytes(auth.tenant_id, artifact.storage_key)
        return artifact, raw_bytes
