"""Application service for simulation lifecycle validation, queuing, controls, and SSE."""

import uuid
from datetime import UTC, datetime
from typing import Any

from redis import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.schemas.scenario import ScenarioPayload
from backend.app.core.exceptions import (
    ConflictError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationAppError,
)
from backend.app.infrastructure.db.base import utc_now
from backend.app.modules.campaigns.models import CampaignVersion
from backend.app.modules.canonical_data.models import DigitalTwinSnapshot
from backend.app.modules.channels.models import SalesChannel
from backend.app.modules.configurations.models import BusinessConfigurationVersion
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.locations.models import BusinessLocation
from backend.app.modules.personas.models import CustomerPersona
from backend.app.modules.scenarios.models import ScenarioDefinition, ScenarioVersion
from backend.app.modules.simulations.models import (
    SimulationActorInstance,
    SimulationConfiguration,
    SimulationEvent,
    SimulationRun,
)
from backend.app.modules.simulations.schemas import (
    SimulationActorInstanceResponse,
    SimulationConfigurationResponse,
    SimulationCreateRequest,
    SimulationEventResponse,
    SimulationRunDetailResponse,
    SimulationRunResponse,
)
from backend.app.modules.tenants.repositories import AuditLogRepository
from backend.app.workers.queue import SimulationJob, SimulationJobQueue

TERMINAL_STATES = frozenset({"completed", "failed", "cancelled"})


class SimulationService:
    """Manages simulation campaign setup, validation, queuing, pause/resume/cancel, and events."""

    def __init__(self, session: Session, job_queue: SimulationJobQueue | None = None) -> None:
        self.session = session
        self.job_queue = job_queue
        self.audit = AuditLogRepository(session)

    def _get_run_or_404(self, tenant_id: uuid.UUID, run_id: uuid.UUID) -> SimulationRun:
        run = self.session.scalar(
            select(SimulationRun).where(
                SimulationRun.id == run_id,
                SimulationRun.tenant_id == tenant_id,
            )
        )
        if run is None:
            raise NotFoundError("Simulation run not found.")
        return run

    def _record_event(
        self,
        *,
        tenant_id: uuid.UUID,
        run_id: uuid.UUID,
        event_type: str,
        status: str,
        message: str,
        correlation_id: str | None,
        payload: dict[str, Any] | None = None,
    ) -> SimulationEvent:
        ev = SimulationEvent(
            tenant_id=tenant_id,
            simulation_run_id=run_id,
            event_type=event_type,
            status=status,
            message=message[:500],
            payload=payload or {},
            correlation_id=correlation_id or str(uuid.uuid4()),
        )
        self.session.add(ev)
        return ev

    def list_runs(self, auth: RequestAuthContext) -> list[SimulationRunResponse]:
        runs = list(
            self.session.scalars(
                select(SimulationRun)
                .where(SimulationRun.tenant_id == auth.tenant_id)
                .order_by(SimulationRun.created_at.desc())
            ).all()
        )
        return [SimulationRunResponse.model_validate(r) for r in runs]

    def get_run_detail(
        self, auth: RequestAuthContext, run_id: uuid.UUID
    ) -> SimulationRunDetailResponse:
        run = self._get_run_or_404(auth.tenant_id, run_id)
        cfg = self.session.scalar(
            select(SimulationConfiguration).where(
                SimulationConfiguration.id == run.simulation_configuration_id,
                SimulationConfiguration.tenant_id == auth.tenant_id,
            )
        )
        if cfg is None:
            raise NotFoundError("Simulation configuration not found.")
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
        events = list(
            self.session.scalars(
                select(SimulationEvent)
                .where(
                    SimulationEvent.simulation_run_id == run.id,
                    SimulationEvent.tenant_id == auth.tenant_id,
                )
                .order_by(SimulationEvent.created_at.asc())
            ).all()
        )
        base = SimulationRunResponse.model_validate(run)
        return SimulationRunDetailResponse(
            **base.model_dump(),
            configuration=SimulationConfigurationResponse.model_validate(cfg),
            actors=[SimulationActorInstanceResponse.model_validate(a) for a in actors],
            events=[SimulationEventResponse.model_validate(e) for e in events],
        )

    def list_events(
        self, auth: RequestAuthContext, run_id: uuid.UUID
    ) -> list[SimulationEventResponse]:
        self._get_run_or_404(auth.tenant_id, run_id)
        events = list(
            self.session.scalars(
                select(SimulationEvent)
                .where(
                    SimulationEvent.simulation_run_id == run_id,
                    SimulationEvent.tenant_id == auth.tenant_id,
                )
                .order_by(SimulationEvent.created_at.asc())
            ).all()
        )
        return [SimulationEventResponse.model_validate(e) for e in events]

    def create_simulation(
        self, auth: RequestAuthContext, payload: SimulationCreateRequest
    ) -> SimulationRunDetailResponse:
        if payload.idempotency_key:
            existing = self.session.scalar(
                select(SimulationRun).where(
                    SimulationRun.tenant_id == auth.tenant_id,
                    SimulationRun.idempotency_key == payload.idempotency_key,
                )
            )
            if existing is not None:
                return self.get_run_detail(auth, existing.id)

        self._validate_configuration_inputs(auth.tenant_id, payload)

        cfg = SimulationConfiguration(
            tenant_id=auth.tenant_id,
            name=payload.name.strip(),
            campaign_version_id=payload.campaign_version_id,
            snapshot_id=payload.snapshot_id,
            business_configuration_version_id=payload.business_configuration_version_id,
            channel_codes=payload.channel_codes,
            location_codes=payload.location_codes,
            persona_ids=[str(pid) for pid in payload.persona_ids],
            scenario_ids=[str(sid) for sid in payload.scenario_ids],
            journey_count=payload.journey_count,
            concurrency_level=payload.concurrency_level,
            max_total_steps=payload.max_total_steps,
            max_duration_seconds=payload.max_duration_seconds,
            seed=payload.seed,
            created_by_user_id=auth.user_id,
        )
        self.session.add(cfg)
        self.session.flush()

        run = SimulationRun(
            tenant_id=auth.tenant_id,
            simulation_configuration_id=cfg.id,
            campaign_version_id=payload.campaign_version_id,
            snapshot_id=payload.snapshot_id,
            business_configuration_version_id=payload.business_configuration_version_id,
            status="draft",
            seed=payload.seed,
            concurrency_level=payload.concurrency_level,
            total_journeys=payload.journey_count,
            max_retries=payload.max_retries,
            idempotency_key=payload.idempotency_key,
            created_by_user_id=auth.user_id,
        )
        self.session.add(run)
        self.session.flush()

        self._record_event(
            tenant_id=auth.tenant_id,
            run_id=run.id,
            event_type="simulation.created",
            status="draft",
            message=f"Simulation campaign '{cfg.name}' created in draft state.",
            correlation_id=auth.correlation_id,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="simulation.created",
            resource_type="simulation_run",
            resource_id=str(run.id),
            correlation_id=auth.correlation_id,
            details={"name": cfg.name, "seed": payload.seed},
        )
        self.session.commit()

        if payload.auto_start:
            return self.start_run(auth, run.id)
        return self.get_run_detail(auth, run.id)

    def _validate_configuration_inputs(
        self, tenant_id: uuid.UUID, payload: SimulationCreateRequest
    ) -> list[tuple[uuid.UUID, ScenarioPayload]]:
        camp_ver = self.session.scalar(
            select(CampaignVersion).where(
                CampaignVersion.id == payload.campaign_version_id,
                CampaignVersion.tenant_id == tenant_id,
            )
        )
        if camp_ver is None:
            raise ValidationAppError(
                message="Selected campaign version was not found.",
                code="INVALID_SIMULATION_CONFIG",
            )
        if camp_ver.status not in {"published", "superseded"}:
            raise ValidationAppError(
                message="Campaign version must be published before simulation.",
                code="UNPUBLISHED_CAMPAIGN_VERSION",
            )

        snapshot = self.session.scalar(
            select(DigitalTwinSnapshot).where(
                DigitalTwinSnapshot.id == payload.snapshot_id,
                DigitalTwinSnapshot.tenant_id == tenant_id,
            )
        )
        if snapshot is None:
            raise ValidationAppError(
                message="Selected Digital Twin snapshot was not found.",
                code="INVALID_SIMULATION_CONFIG",
            )
        if snapshot.status == "incomplete":
            raise ValidationAppError(
                message="Selected Digital Twin snapshot is incomplete.",
                code="INCOMPLETE_SNAPSHOT",
            )

        cfg_ver = self.session.scalar(
            select(BusinessConfigurationVersion).where(
                BusinessConfigurationVersion.id == payload.business_configuration_version_id,
                BusinessConfigurationVersion.tenant_id == tenant_id,
            )
        )
        if cfg_ver is None or cfg_ver.status not in {"published", "superseded"}:
            raise ValidationAppError(
                message="Business configuration version must exist and be published.",
                code="UNPUBLISHED_CONFIG_VERSION",
            )

        known_channels = {
            c.code.upper()
            for c in self.session.scalars(
                select(SalesChannel).where(SalesChannel.tenant_id == tenant_id)
            ).all()
        }
        missing_ch = [ch for ch in payload.channel_codes if ch.upper() not in known_channels]
        if missing_ch:
            raise ValidationAppError(
                message=f"Unknown sales channel code(s): {', '.join(missing_ch)}.",
                code="UNKNOWN_CHANNEL",
            )

        known_locs = {
            loc.code.upper()
            for loc in self.session.scalars(
                select(BusinessLocation).where(BusinessLocation.tenant_id == tenant_id)
            ).all()
        }
        missing_locs = [loc for loc in payload.location_codes if loc.upper() not in known_locs]
        if missing_locs:
            raise ValidationAppError(
                message=f"Unknown location code(s): {', '.join(missing_locs)}.",
                code="UNKNOWN_LOCATION",
            )

        for pid in payload.persona_ids:
            persona = self.session.scalar(
                select(CustomerPersona).where(
                    CustomerPersona.id == pid, CustomerPersona.tenant_id == tenant_id
                )
            )
            if persona is None:
                raise ValidationAppError(
                    message=f"Customer persona '{pid}' not found.",
                    code="UNKNOWN_PERSONA",
                )

        loaded_scenarios: list[tuple[uuid.UUID, ScenarioPayload]] = []
        for sid in payload.scenario_ids:
            sc = self.session.scalar(
                select(ScenarioDefinition).where(
                    ScenarioDefinition.id == sid, ScenarioDefinition.tenant_id == tenant_id
                )
            )
            if sc is None or sc.active_version_id is None:
                raise ValidationAppError(
                    message=f"Scenario '{sid}' not found or lacks active version.",
                    code="UNKNOWN_SCENARIO",
                )
            if not sc.is_enabled:
                raise ValidationAppError(
                    message=f"Scenario '{sc.name}' is disabled.",
                    code="SCENARIO_DISABLED",
                )
            ver = self.session.scalar(
                select(ScenarioVersion).where(
                    ScenarioVersion.id == sc.active_version_id,
                    ScenarioVersion.tenant_id == tenant_id,
                )
            )
            if ver is None or ver.status != "validated":
                raise ValidationAppError(
                    message=f"Scenario '{sc.name}' is not in validated status.",
                    code="SCENARIO_NOT_VALIDATED",
                )
            loaded_scenarios.append((sc.id, ScenarioPayload.model_validate(ver.scenario_payload)))

        return loaded_scenarios

    def start_run(
        self, auth: RequestAuthContext, run_id: uuid.UUID
    ) -> SimulationRunDetailResponse:
        run = self._get_run_or_404(auth.tenant_id, run_id)

        # Idempotent start if already queued or running
        if run.status in {"queued", "running"}:
            return self.get_run_detail(auth, run.id)
        if run.status != "draft":
            raise ConflictError(
                f"Simulation in '{run.status}' status cannot be started; use resume if paused."
            )

        cfg = self.session.scalar(
            select(SimulationConfiguration).where(
                SimulationConfiguration.id == run.simulation_configuration_id,
                SimulationConfiguration.tenant_id == auth.tenant_id,
            )
        )
        if cfg is None:
            raise NotFoundError("Simulation configuration not found.")

        run.status = "validating"
        self._record_event(
            tenant_id=auth.tenant_id,
            run_id=run.id,
            event_type="simulation.validating",
            status="validating",
            message="Validating campaign, snapshot, policy, channels, locations, and scenarios.",
            correlation_id=auth.correlation_id,
        )
        self.session.flush()

        try:
            check_req = SimulationCreateRequest(
                name=cfg.name,
                campaign_version_id=cfg.campaign_version_id,
                snapshot_id=cfg.snapshot_id,
                business_configuration_version_id=cfg.business_configuration_version_id,
                channel_codes=cfg.channel_codes,
                location_codes=cfg.location_codes,
                persona_ids=[uuid.UUID(p) for p in cfg.persona_ids],
                scenario_ids=[uuid.UUID(s) for s in cfg.scenario_ids],
                journey_count=cfg.journey_count,
                concurrency_level=cfg.concurrency_level,
                max_total_steps=cfg.max_total_steps,
                max_duration_seconds=cfg.max_duration_seconds,
                seed=cfg.seed,
            )
            loaded_scenarios = self._validate_configuration_inputs(auth.tenant_id, check_req)
        except ValidationAppError as exc:
            run.status = "failed"
            run.last_error = exc.message
            run.completed_at = utc_now()
            self._record_event(
                tenant_id=auth.tenant_id,
                run_id=run.id,
                event_type="simulation.validation_failed",
                status="failed",
                message=exc.message,
                correlation_id=auth.correlation_id,
            )
            self.session.commit()
            raise

        # Schedule deterministic SimulationActorInstance rows up to journey_count
        existing_actors = self.session.scalars(
            select(SimulationActorInstance).where(
                SimulationActorInstance.simulation_run_id == run.id,
                SimulationActorInstance.tenant_id == auth.tenant_id,
            )
        ).first()
        if existing_actors is None:
            persona_uuids = [uuid.UUID(p) for p in cfg.persona_ids]
            loc_codes = cfg.location_codes
            for j_idx in range(cfg.journey_count):
                sc_id, sc_payload = loaded_scenarios[j_idx % len(loaded_scenarios)]
                actor_plan = sc_payload.actor_journeys[j_idx % len(sc_payload.actor_journeys)]
                persona_id = persona_uuids[j_idx % len(persona_uuids)] if persona_uuids else None
                loc_code = loc_codes[j_idx % len(loc_codes)] if loc_codes else None
                self.session.add(
                    SimulationActorInstance(
                        tenant_id=auth.tenant_id,
                        simulation_run_id=run.id,
                        scenario_id=sc_id,
                        persona_id=persona_id,
                        journey_index=j_idx,
                        actor_key=f"{actor_plan.actor_key}_j{j_idx + 1}",
                        channel_type=actor_plan.channel_type,
                        location_code=loc_code,
                        status="pending",
                        steps_completed=0,
                        total_steps=len(actor_plan.steps),
                    )
                )

        run.status = "queued"
        self._record_event(
            tenant_id=auth.tenant_id,
            run_id=run.id,
            event_type="simulation.queued",
            status="queued",
            message=f"Queued {cfg.journey_count} virtual journey(s) for background execution.",
            correlation_id=auth.correlation_id,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="simulation.queued",
            resource_type="simulation_run",
            resource_id=str(run.id),
            correlation_id=auth.correlation_id,
        )
        self.session.commit()

        self._enqueue_job(auth.tenant_id, run.id, auth.correlation_id)
        return self.get_run_detail(auth, run.id)

    def pause_run(
        self, auth: RequestAuthContext, run_id: uuid.UUID
    ) -> SimulationRunDetailResponse:
        run = self._get_run_or_404(auth.tenant_id, run_id)
        if run.status in {"pausing", "paused"}:
            return self.get_run_detail(auth, run.id)
        if run.status in TERMINAL_STATES or run.status in {"draft", "validating", "cancelling"}:
            raise ConflictError(f"Cannot pause simulation in '{run.status}' state.")

        if run.status == "queued":
            run.status = "paused"
            self._record_event(
                tenant_id=auth.tenant_id,
                run_id=run.id,
                event_type="simulation.paused",
                status="paused",
                message="Queued simulation paused cleanly before worker execution.",
                correlation_id=auth.correlation_id,
            )
        else:
            run.status = "pausing"
            self._record_event(
                tenant_id=auth.tenant_id,
                run_id=run.id,
                event_type="simulation.pausing",
                status="pausing",
                message="Pause requested; worker will checkpoint after active batch.",
                correlation_id=auth.correlation_id,
            )
        self.session.commit()
        return self.get_run_detail(auth, run.id)

    def resume_run(
        self, auth: RequestAuthContext, run_id: uuid.UUID
    ) -> SimulationRunDetailResponse:
        run = self._get_run_or_404(auth.tenant_id, run_id)
        if run.status in {"queued", "running"}:
            return self.get_run_detail(auth, run.id)
        if run.status != "paused":
            raise ConflictError(f"Only paused simulations can resume (current: '{run.status}').")

        run.status = "queued"
        self._record_event(
            tenant_id=auth.tenant_id,
            run_id=run.id,
            event_type="simulation.resumed",
            status="queued",
            message="Simulation resumed from checkpoint and re-queued.",
            correlation_id=auth.correlation_id,
        )
        self.session.commit()
        self._enqueue_job(auth.tenant_id, run.id, auth.correlation_id)
        return self.get_run_detail(auth, run.id)

    def cancel_run(
        self, auth: RequestAuthContext, run_id: uuid.UUID
    ) -> SimulationRunDetailResponse:
        run = self._get_run_or_404(auth.tenant_id, run_id)
        if run.status in {"cancelling", "cancelled"}:
            return self.get_run_detail(auth, run.id)
        if run.status in {"completed", "failed"}:
            raise ConflictError(f"Cannot cancel simulation in terminal '{run.status}' state.")

        if run.status in {"draft", "validating", "queued", "paused"}:
            pending = list(
                self.session.scalars(
                    select(SimulationActorInstance).where(
                        SimulationActorInstance.simulation_run_id == run.id,
                        SimulationActorInstance.tenant_id == auth.tenant_id,
                        SimulationActorInstance.status.in_(["pending", "running"]),
                    )
                ).all()
            )
            for actor in pending:
                actor.status = "cancelled"
            run.status = "cancelled"
            run.active_journeys = 0
            run.completed_at = utc_now()
            self._record_event(
                tenant_id=auth.tenant_id,
                run_id=run.id,
                event_type="simulation.cancelled",
                status="cancelled",
                message="Simulation cancelled cleanly.",
                correlation_id=auth.correlation_id,
            )
        else:
            run.status = "cancelling"
            self._record_event(
                tenant_id=auth.tenant_id,
                run_id=run.id,
                event_type="simulation.cancelling",
                status="cancelling",
                message="Cancellation requested; worker will halt after active batch.",
                correlation_id=auth.correlation_id,
            )
        self.session.commit()
        return self.get_run_detail(auth, run.id)

    def _enqueue_job(
        self, tenant_id: uuid.UUID, run_id: uuid.UUID, correlation_id: str | None
    ) -> None:
        if self.job_queue is None:
            return
        try:
            self.job_queue.enqueue(
                SimulationJob(
                    tenant_id=tenant_id,
                    run_id=run_id,
                    correlation_id=correlation_id or str(uuid.uuid4()),
                    enqueued_at=datetime.now(UTC).isoformat(),
                )
            )
        except RedisError as exc:
            raise ServiceUnavailableError(
                message="Simulation job queue (Redis) is currently unavailable.",
                code="QUEUE_UNAVAILABLE",
            ) from exc
