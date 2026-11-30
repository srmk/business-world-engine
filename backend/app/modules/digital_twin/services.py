"""Application service bridging HTTP API and the isolated simulation Digital Twin."""

import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.schemas.scenario import ScenarioPayload
from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.modules.digital_twin.schemas import (
    ActorExecutionSummaryResponse,
    AuditRunDetailResponse,
    AuditRunSummaryResponse,
    ExecuteCommandRequest,
    ExecuteScenarioRequest,
    ExecuteScenarioResponse,
    InvariantResultResponse,
    SimulationFindingResponse,
    TwinCreateRequest,
    TwinInventoryResponse,
    TwinOrderResponse,
    TwinTraceEventResponse,
    TwinWorkspaceResponse,
)
from backend.app.modules.findings.lifecycle import enrich_findings_for_audit
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.scenarios.repositories import ScenarioRepository
from backend.app.modules.tenants.repositories import AuditLogRepository
from simulation.actors.runner import VirtualActorRunner
from simulation.digital_twin.manager import DigitalTwinLifecycleError, DigitalTwinManager
from simulation.digital_twin.models import (
    DigitalTwinWorkspace,
    TwinInventoryPosition,
    TwinOrder,
    TwinTraceEvent,
)
from simulation.invariants.auditor import InvariantAuditError, InvariantAuditor
from simulation.invariants.models import (
    DigitalTwinAuditRun,
    InvariantResultRecord,
    SimulationFindingRecord,
)
from simulation.transactions.engine import TransactionEngine


class DigitalTwinService:
    """Orchestrates tenant-isolated Digital Twin lifecycle, commands, and trace queries."""

    def __init__(
        self,
        session: Session,
        session_factory: Callable[[], Session] | None = None,
    ) -> None:
        self.session = session
        self.session_factory = session_factory
        self.manager = DigitalTwinManager()
        self.scenarios = ScenarioRepository(session)
        self.audit = AuditLogRepository(session)

    def _get_workspace_or_404(
        self, tenant_id: uuid.UUID, twin_id: uuid.UUID
    ) -> DigitalTwinWorkspace:
        ws = self.session.scalar(
            select(DigitalTwinWorkspace).where(
                DigitalTwinWorkspace.id == twin_id,
                DigitalTwinWorkspace.tenant_id == tenant_id,
            )
        )
        if ws is None:
            raise NotFoundError("Digital Twin workspace not found.")
        return ws

    def _to_response(self, ws: DigitalTwinWorkspace) -> TwinWorkspaceResponse:
        state_hash = self.manager.compute_state_hash(
            self.session, tenant_id=ws.tenant_id, twin_id=ws.id
        )
        base = TwinWorkspaceResponse.model_validate(ws)
        base.current_state_hash = state_hash
        return base

    def list_workspaces(self, auth: RequestAuthContext) -> list[TwinWorkspaceResponse]:
        items = list(
            self.session.scalars(
                select(DigitalTwinWorkspace)
                .where(DigitalTwinWorkspace.tenant_id == auth.tenant_id)
                .order_by(DigitalTwinWorkspace.created_at.desc())
            ).all()
        )
        return [self._to_response(item) for item in items]

    def get_workspace(
        self, auth: RequestAuthContext, twin_id: uuid.UUID
    ) -> TwinWorkspaceResponse:
        return self._to_response(self._get_workspace_or_404(auth.tenant_id, twin_id))

    def create_workspace(
        self, auth: RequestAuthContext, payload: TwinCreateRequest
    ) -> TwinWorkspaceResponse:
        try:
            ws = self.manager.create_workspace_from_snapshot(
                self.session,
                tenant_id=auth.tenant_id,
                snapshot_id=payload.snapshot_id,
                business_configuration_version_id=payload.business_configuration_version_id,
                name=payload.name,
                campaign_version_id=payload.campaign_version_id,
                seed=payload.seed,
                created_by_user_id=auth.user_id,
            )
        except DigitalTwinLifecycleError as exc:
            raise ConflictError(str(exc)) from exc

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="digital_twin.created",
            resource_type="dt_workspace",
            resource_id=str(ws.id),
            correlation_id=auth.correlation_id,
            details={"snapshot_id": str(payload.snapshot_id), "seed": payload.seed},
        )
        self.session.commit()
        return self._to_response(ws)

    def reset_workspace(
        self, auth: RequestAuthContext, twin_id: uuid.UUID
    ) -> TwinWorkspaceResponse:
        try:
            ws = self.manager.reset_workspace(
                self.session, tenant_id=auth.tenant_id, twin_id=twin_id
            )
        except DigitalTwinLifecycleError as exc:
            raise NotFoundError(str(exc)) from exc

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="digital_twin.reset",
            resource_type="dt_workspace",
            resource_id=str(ws.id),
            correlation_id=auth.correlation_id,
        )
        self.session.commit()
        return self._to_response(ws)

    def execute_command(
        self,
        auth: RequestAuthContext,
        twin_id: uuid.UUID,
        payload: ExecuteCommandRequest,
    ) -> TwinWorkspaceResponse | object:
        self._get_workspace_or_404(auth.tenant_id, twin_id)
        engine = TransactionEngine(session_factory=self.session_factory)
        result = engine.execute(
            tenant_id=auth.tenant_id,
            twin_id=twin_id,
            request=payload,
            session=None if self.session_factory is not None else self.session,
        )
        if self.session_factory is None:
            self.session.commit()
        return result

    def execute_scenario(
        self,
        auth: RequestAuthContext,
        twin_id: uuid.UUID,
        payload: ExecuteScenarioRequest,
    ) -> ExecuteScenarioResponse:
        ws = self._get_workspace_or_404(auth.tenant_id, twin_id)
        scenario = self.scenarios.get_scenario(auth.tenant_id, payload.scenario_id)
        if scenario is None or scenario.active_version_id is None:
            raise NotFoundError("Scenario definition not found.")
        version = self.scenarios.get_version(auth.tenant_id, scenario.active_version_id)
        if version is None or version.status != "validated":
            raise ConflictError("Scenario must have a validated active version before execution.")

        parsed_scenario = ScenarioPayload.model_validate(version.scenario_payload)
        if payload.reset_before_run:
            self.manager.reset_workspace(self.session, tenant_id=auth.tenant_id, twin_id=twin_id)
            self.session.commit()

        engine = TransactionEngine(session_factory=self.session_factory)
        runner = VirtualActorRunner(engine)
        summary = runner.execute_scenario(
            tenant_id=auth.tenant_id,
            twin_id=ws.id,
            scenario=parsed_scenario,
            scenario_id=scenario.id,
            seed=ws.seed,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="digital_twin.scenario_executed",
            resource_type="dt_workspace",
            resource_id=str(ws.id),
            correlation_id=auth.correlation_id,
            details={
                "scenario_id": str(scenario.id),
                "run_id": str(summary.run_id),
                "succeeded": summary.succeeded_commands,
                "rejected": summary.rejected_commands,
            },
        )
        self.session.commit()
        return ExecuteScenarioResponse(
            run_id=summary.run_id,
            twin_id=summary.twin_id,
            scenario_name=summary.scenario_name,
            concurrent_mode=summary.concurrent_mode,
            total_commands=summary.total_commands,
            succeeded_commands=summary.succeeded_commands,
            rejected_commands=summary.rejected_commands,
            replayed_commands=summary.replayed_commands,
            final_state_hash=summary.final_state_hash,
            actor_summaries=[
                ActorExecutionSummaryResponse(
                    actor_key=a.actor_key,
                    channel_type=a.channel_type,
                    step_results=a.step_results,
                )
                for a in summary.actor_summaries
            ],
        )

    def list_inventory(
        self, auth: RequestAuthContext, twin_id: uuid.UUID
    ) -> list[TwinInventoryResponse]:
        self._get_workspace_or_404(auth.tenant_id, twin_id)
        items = list(
            self.session.scalars(
                select(TwinInventoryPosition)
                .where(
                    TwinInventoryPosition.twin_id == twin_id,
                    TwinInventoryPosition.tenant_id == auth.tenant_id,
                )
                .order_by(
                    TwinInventoryPosition.sku.asc(),
                    TwinInventoryPosition.location_code.asc(),
                )
            ).all()
        )
        return [TwinInventoryResponse.model_validate(i) for i in items]

    def list_orders(
        self, auth: RequestAuthContext, twin_id: uuid.UUID
    ) -> list[TwinOrderResponse]:
        self._get_workspace_or_404(auth.tenant_id, twin_id)
        items = list(
            self.session.scalars(
                select(TwinOrder)
                .where(
                    TwinOrder.twin_id == twin_id,
                    TwinOrder.tenant_id == auth.tenant_id,
                )
                .order_by(TwinOrder.created_at.desc())
            ).all()
        )
        return [TwinOrderResponse.model_validate(o) for o in items]

    def list_traces(
        self, auth: RequestAuthContext, twin_id: uuid.UUID, limit: int = 100
    ) -> list[TwinTraceEventResponse]:
        self._get_workspace_or_404(auth.tenant_id, twin_id)
        items = list(
            self.session.scalars(
                select(TwinTraceEvent)
                .where(
                    TwinTraceEvent.twin_id == twin_id,
                    TwinTraceEvent.tenant_id == auth.tenant_id,
                )
                .order_by(TwinTraceEvent.created_at.desc())
                .limit(min(limit, 500))
            ).all()
        )
        return [TwinTraceEventResponse.model_validate(t) for t in items]

    def run_audit(
        self, auth: RequestAuthContext, twin_id: uuid.UUID
    ) -> AuditRunDetailResponse:
        self._get_workspace_or_404(auth.tenant_id, twin_id)
        try:
            bundle = InvariantAuditor().audit_twin(
                self.session,
                tenant_id=auth.tenant_id,
                twin_id=twin_id,
                created_by_user_id=auth.user_id,
            )
            enrich_findings_for_audit(
                self.session,
                tenant_id=auth.tenant_id,
                twin_id=twin_id,
                findings=bundle.findings,
            )
        except InvariantAuditError as exc:
            raise NotFoundError(str(exc)) from exc

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="digital_twin.audited",
            resource_type="dt_audit_run",
            resource_id=str(bundle.audit_run.id),
            correlation_id=auth.correlation_id,
            details={
                "twin_id": str(twin_id),
                "overall_status": bundle.audit_run.overall_status,
                "failed_count": bundle.audit_run.failed_count,
            },
        )
        self.session.commit()
        summary = AuditRunSummaryResponse.model_validate(bundle.audit_run)
        return AuditRunDetailResponse(
            **summary.model_dump(),
            invariant_results=[
                InvariantResultResponse.model_validate(r) for r in bundle.invariant_results
            ],
            findings=[SimulationFindingResponse.model_validate(f) for f in bundle.findings],
        )

    def list_audits(
        self, auth: RequestAuthContext, twin_id: uuid.UUID
    ) -> list[AuditRunSummaryResponse]:
        self._get_workspace_or_404(auth.tenant_id, twin_id)
        runs = list(
            self.session.scalars(
                select(DigitalTwinAuditRun)
                .where(
                    DigitalTwinAuditRun.twin_id == twin_id,
                    DigitalTwinAuditRun.tenant_id == auth.tenant_id,
                )
                .order_by(DigitalTwinAuditRun.audited_at.desc())
            ).all()
        )
        return [AuditRunSummaryResponse.model_validate(r) for r in runs]

    def get_audit_detail(
        self, auth: RequestAuthContext, twin_id: uuid.UUID, audit_run_id: uuid.UUID
    ) -> AuditRunDetailResponse:
        self._get_workspace_or_404(auth.tenant_id, twin_id)
        run = self.session.scalar(
            select(DigitalTwinAuditRun).where(
                DigitalTwinAuditRun.id == audit_run_id,
                DigitalTwinAuditRun.twin_id == twin_id,
                DigitalTwinAuditRun.tenant_id == auth.tenant_id,
            )
        )
        if run is None:
            raise NotFoundError("Invariant audit run not found.")

        results = list(
            self.session.scalars(
                select(InvariantResultRecord).where(
                    InvariantResultRecord.audit_run_id == run.id,
                    InvariantResultRecord.tenant_id == auth.tenant_id,
                )
            ).all()
        )
        findings = list(
            self.session.scalars(
                select(SimulationFindingRecord).where(
                    SimulationFindingRecord.audit_run_id == run.id,
                    SimulationFindingRecord.tenant_id == auth.tenant_id,
                )
            ).all()
        )
        summary = AuditRunSummaryResponse.model_validate(run)
        return AuditRunDetailResponse(
            **summary.model_dump(),
            invariant_results=[InvariantResultResponse.model_validate(r) for r in results],
            findings=[SimulationFindingResponse.model_validate(f) for f in findings],
        )
