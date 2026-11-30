"""Application service for findings, evidence timelines, AI root cause, and retesting."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.providers.base import AIProvider, AIProviderError
from ai.providers.claude import ClaudeAIProvider
from ai.providers.deterministic_root_cause import DeterministicRootCauseProvider
from ai.root_cause.explainer import RootCauseExplainer, RootCauseExplanationError
from ai.schemas.scenario import ScenarioPayload
from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationAppError,
)
from backend.app.infrastructure.db.base import utc_now
from backend.app.modules.findings.schemas import (
    FindingDetailResponse,
    FindingExplainRequest,
    FindingHistoryResponse,
    FindingRetestRequest,
    FindingRetestResponse,
    FindingStatusUpdateRequest,
    FindingSummaryResponse,
    FindingTraceEvidenceResponse,
)
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.scenarios.models import ScenarioDefinition, ScenarioVersion
from backend.app.modules.simulations.models import SimulationActorInstance
from backend.app.modules.tenants.repositories import AuditLogRepository
from simulation.actors.runner import VirtualActorRunner
from simulation.digital_twin.manager import DigitalTwinLifecycleError, DigitalTwinManager
from simulation.digital_twin.models import TwinTraceEvent
from simulation.invariants.auditor import InvariantAuditor
from simulation.invariants.models import FindingHistoryRecord, SimulationFindingRecord
from simulation.transactions.engine import TransactionEngine


class FindingsService:
    """Manages findings lifecycle, evidence timelines, AI explanations, and isolated retests."""

    def __init__(
        self,
        session: Session,
        settings: Settings,
        *,
        session_factory: Any = None,
        ai_provider_override: AIProvider | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.session_factory = session_factory
        self.ai_provider_override = ai_provider_override
        self.audit = AuditLogRepository(session)

    def _get_finding_or_404(
        self, tenant_id: uuid.UUID, finding_id: uuid.UUID
    ) -> SimulationFindingRecord:
        finding = self.session.scalar(
            select(SimulationFindingRecord).where(
                SimulationFindingRecord.id == finding_id,
                SimulationFindingRecord.tenant_id == tenant_id,
            )
        )
        if finding is None:
            raise NotFoundError("Finding not found.")
        return finding

    def list_findings(
        self,
        auth: RequestAuthContext,
        *,
        severity: str | None = None,
        status: str | None = None,
        category: str | None = None,
        invariant_id: str | None = None,
        simulation_run_id: uuid.UUID | None = None,
        campaign_version_id: uuid.UUID | None = None,
        sku: str | None = None,
        channel_code: str | None = None,
    ) -> list[FindingSummaryResponse]:
        stmt = select(SimulationFindingRecord).where(
            SimulationFindingRecord.tenant_id == auth.tenant_id
        )
        if severity:
            stmt = stmt.where(SimulationFindingRecord.severity == severity.lower())
        if status:
            stmt = stmt.where(SimulationFindingRecord.finding_status == status.lower())
        if category:
            stmt = stmt.where(SimulationFindingRecord.category == category)
        if invariant_id:
            stmt = stmt.where(SimulationFindingRecord.invariant_id == invariant_id)
        if simulation_run_id:
            stmt = stmt.where(SimulationFindingRecord.simulation_run_id == simulation_run_id)
        if campaign_version_id:
            stmt = stmt.where(SimulationFindingRecord.campaign_version_id == campaign_version_id)

        rows = list(
            self.session.scalars(
                stmt.order_by(SimulationFindingRecord.created_at.desc())
            ).all()
        )
        if sku:
            sku_clean = sku.strip()
            rows = [
                r
                for r in rows
                if any(str(ent.get("sku", "")) == sku_clean for ent in r.affected_entities)
            ]
        if channel_code:
            ch_up = channel_code.strip().upper()
            rows = [
                r
                for r in rows
                if any(
                    str(ent.get("channel_code", "")).upper() == ch_up
                    for ent in r.affected_entities
                )
            ]
        return [FindingSummaryResponse.model_validate(r) for r in rows]

    def get_finding_detail(
        self, auth: RequestAuthContext, finding_id: uuid.UUID
    ) -> FindingDetailResponse:
        finding = self._get_finding_or_404(auth.tenant_id, finding_id)
        trace_uuids: list[uuid.UUID] = []
        for raw_id in finding.evidence_trace_ids:
            try:
                trace_uuids.append(uuid.UUID(str(raw_id)))
            except ValueError:
                continue

        traces: list[TwinTraceEvent] = []
        if trace_uuids:
            traces = list(
                self.session.scalars(
                    select(TwinTraceEvent)
                    .where(
                        TwinTraceEvent.tenant_id == auth.tenant_id,
                        TwinTraceEvent.id.in_(trace_uuids),
                    )
                    .order_by(TwinTraceEvent.created_at.asc())
                ).all()
            )
        elif finding.twin_id:
            traces = list(
                self.session.scalars(
                    select(TwinTraceEvent)
                    .where(
                        TwinTraceEvent.tenant_id == auth.tenant_id,
                        TwinTraceEvent.twin_id == finding.twin_id,
                    )
                    .order_by(TwinTraceEvent.created_at.asc())
                    .limit(50)
                ).all()
            )

        history = list(
            self.session.scalars(
                select(FindingHistoryRecord)
                .where(
                    FindingHistoryRecord.tenant_id == auth.tenant_id,
                    FindingHistoryRecord.finding_id == finding.id,
                )
                .order_by(FindingHistoryRecord.created_at.asc())
            ).all()
        )
        base = FindingSummaryResponse.model_validate(finding)
        return FindingDetailResponse(
            **base.model_dump(),
            evidence_timeline=[FindingTraceEvidenceResponse.model_validate(t) for t in traces],
            history=[FindingHistoryResponse.model_validate(h) for h in history],
        )

    def update_status(
        self,
        auth: RequestAuthContext,
        finding_id: uuid.UUID,
        payload: FindingStatusUpdateRequest,
    ) -> FindingDetailResponse:
        finding = self._get_finding_or_404(auth.tenant_id, finding_id)
        prev_status = finding.finding_status
        finding.finding_status = payload.status
        if payload.status == "resolved":
            finding.resolution_note = payload.note.strip()
            finding.resolved_at = utc_now()

        self.session.add(
            FindingHistoryRecord(
                tenant_id=auth.tenant_id,
                finding_id=finding.id,
                simulation_run_id=finding.simulation_run_id,
                audit_run_id=finding.audit_run_id,
                event_type="status_changed",
                previous_status=prev_status,
                new_status=payload.status,
                note=payload.note.strip(),
                actor_user_id=auth.user_id,
            )
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="finding.status_updated",
            resource_type="simulation_finding",
            resource_id=str(finding.id),
            correlation_id=auth.correlation_id,
            details={"from": prev_status, "to": payload.status},
        )
        self.session.commit()
        return self.get_finding_detail(auth, finding.id)

    def explain_finding(
        self,
        auth: RequestAuthContext,
        finding_id: uuid.UUID,
        payload: FindingExplainRequest,
    ) -> FindingDetailResponse:
        detail = self.get_finding_detail(auth, finding_id)
        finding = self._get_finding_or_404(auth.tenant_id, finding_id)

        verified_trace_ids = list(finding.evidence_trace_ids)
        if not verified_trace_ids and detail.evidence_timeline:
            verified_trace_ids = [str(t.id) for t in detail.evidence_timeline]

        trace_summaries = [
            {
                "trace_id": str(t.id),
                "command_name": t.command_name,
                "actor_key": t.actor_key,
                "channel_code": t.channel_code,
                "result_status": t.result_status,
                "error_code": t.error_code,
            }
            for t in detail.evidence_timeline
        ]

        provider: AIProvider
        if self.ai_provider_override is not None:
            provider = self.ai_provider_override
        elif payload.mode == "deterministic_fixture":
            provider = DeterministicRootCauseProvider(
                invariant_id=finding.invariant_id,
                expected_result=finding.expected_result,
                actual_result=finding.actual_result,
                affected_entities=finding.affected_entities,
                evidence_trace_ids=verified_trace_ids,
            )
        else:
            provider = ClaudeAIProvider(
                api_key=self.settings.anthropic_api_key,
                model=self.settings.anthropic_model,
                timeout_seconds=self.settings.ai_timeout_seconds,
            )

        explainer = RootCauseExplainer(provider)
        try:
            explanation = explainer.explain(
                invariant_id=finding.invariant_id,
                title=finding.title,
                expected_result=finding.expected_result,
                actual_result=finding.actual_result,
                affected_entities=finding.affected_entities,
                evidence_trace_ids=verified_trace_ids,
                trace_summaries=trace_summaries,
            )
        except AIProviderError as exc:
            raise ServiceUnavailableError(
                message=str(exc), code="AI_PROVIDER_UNAVAILABLE"
            ) from exc
        except RootCauseExplanationError as exc:
            raise ValidationAppError(message=str(exc), code="INVALID_AI_OUTPUT") from exc

        finding.ai_explanation = explanation.model_dump(mode="json")
        self.session.add(
            FindingHistoryRecord(
                tenant_id=auth.tenant_id,
                finding_id=finding.id,
                simulation_run_id=finding.simulation_run_id,
                audit_run_id=finding.audit_run_id,
                event_type="ai_explained",
                previous_status=finding.finding_status,
                new_status=finding.finding_status,
                note=f"Generated AI-assisted root-cause note via {explanation.provider}.",
                actor_user_id=auth.user_id,
                details={"provider": explanation.provider, "model_name": explanation.model_name},
            )
        )
        self.session.commit()
        return self.get_finding_detail(auth, finding.id)

    def retest_finding(
        self,
        auth: RequestAuthContext,
        finding_id: uuid.UUID,
        payload: FindingRetestRequest,
    ) -> FindingRetestResponse:
        """Create a new isolated Digital Twin, replay scenarios, and record retest history."""
        finding = self._get_finding_or_404(auth.tenant_id, finding_id)
        cfg_ver_id = (
            payload.business_configuration_version_id
            or finding.business_configuration_version_id
        )
        snap_id = payload.snapshot_id or finding.snapshot_id

        try:
            retest_ws = DigitalTwinManager().create_workspace_from_snapshot(
                self.session,
                tenant_id=auth.tenant_id,
                snapshot_id=snap_id,
                business_configuration_version_id=cfg_ver_id,
                campaign_version_id=finding.campaign_version_id,
                name=f"Retest-{finding.invariant_id}-{str(finding.id)[:6]}",
                seed=int(finding.reproduction_details.get("seed", 42)),
                created_by_user_id=auth.user_id,
            )
            self.session.commit()
        except DigitalTwinLifecycleError as exc:
            raise ConflictError(str(exc)) from exc

        # Replay scenarios from original SimulationRun if present
        if finding.simulation_run_id is not None:
            actors = list(
                self.session.scalars(
                    select(SimulationActorInstance)
                    .where(
                        SimulationActorInstance.simulation_run_id == finding.simulation_run_id,
                        SimulationActorInstance.tenant_id == auth.tenant_id,
                    )
                    .order_by(SimulationActorInstance.journey_index.asc())
                ).all()
            )
            seen_scenarios: list[uuid.UUID] = []
            for a in actors:
                if a.scenario_id not in seen_scenarios:
                    seen_scenarios.append(a.scenario_id)

            if self.session_factory is not None:
                runner = VirtualActorRunner(TransactionEngine(session_factory=self.session_factory))
                for sc_id in seen_scenarios:
                    sc = self.session.scalar(
                        select(ScenarioDefinition).where(
                            ScenarioDefinition.id == sc_id,
                            ScenarioDefinition.tenant_id == auth.tenant_id,
                        )
                    )
                    if sc and sc.active_version_id:
                        ver = self.session.get(ScenarioVersion, sc.active_version_id)
                        if ver is not None:
                            runner.execute_scenario(
                                tenant_id=auth.tenant_id,
                                twin_id=retest_ws.id,
                                scenario=ScenarioPayload.model_validate(ver.scenario_payload),
                                scenario_id=sc.id,
                                seed=retest_ws.seed,
                            )

        bundle = InvariantAuditor().audit_twin(
            self.session,
            tenant_id=auth.tenant_id,
            twin_id=retest_ws.id,
            created_by_user_id=auth.user_id,
        )
        target_res = next(
            (r for r in bundle.invariant_results if r.invariant_id == finding.invariant_id),
            None,
        )
        retest_status = target_res.status if target_res is not None else "UNVERIFIED"
        passed = retest_status == "PASS"

        prev_status = finding.finding_status
        if passed and payload.resolve_on_pass:
            finding.finding_status = "resolved"
            finding.resolved_at = utc_now()
            finding.resolution_note = (
                f"Resolved via isolated retest audit {bundle.audit_run.id}."
            )

        hist = FindingHistoryRecord(
            tenant_id=auth.tenant_id,
            finding_id=finding.id,
            simulation_run_id=finding.simulation_run_id,
            audit_run_id=bundle.audit_run.id,
            event_type="retest_passed" if passed else "retest_failed",
            previous_status=prev_status,
            new_status=finding.finding_status,
            note=(
                f"Retest invariant {finding.invariant_id} returned '{retest_status}' "
                f"on config {cfg_ver_id}."
            ),
            actor_user_id=auth.user_id,
            details={
                "retest_twin_id": str(retest_ws.id),
                "retest_audit_run_id": str(bundle.audit_run.id),
                "config_version_id": str(cfg_ver_id),
                "snapshot_id": str(snap_id),
                "retest_status": retest_status,
            },
        )
        self.session.add(hist)
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="finding.retested",
            resource_type="simulation_finding",
            resource_id=str(finding.id),
            correlation_id=auth.correlation_id,
            details={"retest_status": retest_status, "passed": passed},
        )
        self.session.commit()
        return FindingRetestResponse(
            finding_id=finding.id,
            retest_twin_id=retest_ws.id,
            retest_audit_run_id=bundle.audit_run.id,
            invariant_id=finding.invariant_id,
            retest_status=retest_status,
            passed=passed,
            finding_status=finding.finding_status,
            history_entry=FindingHistoryResponse.model_validate(hist),
        )
