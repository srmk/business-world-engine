"""Resilient background simulation worker executing actor journeys and invariant audits."""

import threading
import uuid
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy import event, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session, SessionTransaction

from ai.schemas.scenario import ScenarioPayload
from backend.app.infrastructure.db.base import utc_now
from backend.app.modules.findings.lifecycle import enrich_findings_for_audit
from backend.app.modules.scenarios.models import ScenarioDefinition, ScenarioVersion
from backend.app.modules.simulations.models import (
    SimulationActorInstance,
    SimulationCheckpoint,
    SimulationConfiguration,
    SimulationEvent,
    SimulationRun,
)
from backend.app.modules.tenants.repositories import set_postgres_tenant_context
from backend.app.workers.queue import SimulationJob, SimulationJobQueue
from simulation.commands.schemas import ChannelType, CommandRequest
from simulation.digital_twin.manager import DigitalTwinManager
from simulation.invariants.auditor import InvariantAuditor
from simulation.transactions.engine import TransactionEngine

logger = structlog.get_logger(__name__)


class SimulationWorker:
    """Processes queued SimulationRun jobs with checkpointing, pause/cancel, and retries."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], Session],
        job_queue: SimulationJobQueue | None = None,
        worker_id: str | None = None,
        step_hook: Callable[[SimulationRun, int], None] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._job_queue = job_queue
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self._step_hook = step_hook
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _open_tenant_session(self, tenant_id: uuid.UUID) -> Session:
        """Open a SQLAlchemy session that enforces PostgreSQL RLS tenant context per transaction."""
        db = self._session_factory()
        tid_str = str(tenant_id)

        def _on_after_begin(
            _session: Session, _tx: SessionTransaction, connection: Connection
        ) -> None:
            if connection.dialect.name == "postgresql":
                connection.execute(
                    text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                    {"tid": tid_str},
                )

        event.listen(db, "after_begin", _on_after_begin)
        set_postgres_tenant_context(db, tenant_id)
        return db

    def _tenant_session_factory(self, tenant_id: uuid.UUID) -> Callable[[], Session]:
        return lambda: self._open_tenant_session(tenant_id)

    def process_next_job(self, timeout_seconds: float = 0.2) -> bool:
        """Pop and execute one job from the queue; returns True if a job was processed."""
        if self._job_queue is None:
            return False
        job = self._job_queue.dequeue(timeout_seconds=timeout_seconds)
        if job is None:
            return False
        self.execute_run(
            tenant_id=job.tenant_id,
            run_id=job.run_id,
            correlation_id=job.correlation_id,
        )
        return True

    def start_background_loop(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop, name=f"bwe-{self.worker_id}", daemon=True
        )
        self._thread.start()

    def stop(self, timeout_seconds: float = 3.0) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_seconds)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.process_next_job(timeout_seconds=0.25)
            except Exception as exc:  # pragma: no cover - defensive loop guard
                logger.exception(
                    "simulation.worker.loop_error",
                    worker_id=self.worker_id,
                    error=str(exc),
                )

    def _emit_event(
        self,
        db: Session,
        *,
        tenant_id: uuid.UUID,
        run_id: uuid.UUID,
        event_type: str,
        status: str,
        message: str,
        correlation_id: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        db.add(
            SimulationEvent(
                tenant_id=tenant_id,
                simulation_run_id=run_id,
                event_type=event_type,
                status=status,
                message=message[:500],
                payload=payload or {},
                correlation_id=correlation_id,
            )
        )

    def execute_run(
        self,
        *,
        tenant_id: uuid.UUID,
        run_id: uuid.UUID,
        correlation_id: str | None = None,
    ) -> None:
        """Execute or resume a SimulationRun deterministically from its latest checkpoint."""
        corr_id = correlation_id or str(uuid.uuid4())
        db = self._open_tenant_session(tenant_id)
        try:
            run = db.scalar(
                select(SimulationRun).where(
                    SimulationRun.id == run_id,
                    SimulationRun.tenant_id == tenant_id,
                )
            )
            if run is None:
                return
            if run.status in {"paused", "cancelled", "completed", "failed"}:
                return
            if run.status == "cancelling":
                self._finalize_cancellation(db, run, corr_id)
                db.commit()
                return

            cfg = db.scalar(
                select(SimulationConfiguration).where(
                    SimulationConfiguration.id == run.simulation_configuration_id,
                    SimulationConfiguration.tenant_id == tenant_id,
                )
            )
            if cfg is None:
                run.status = "failed"
                run.last_error = "Simulation configuration not found."
                run.completed_at = utc_now()
                self._emit_event(
                    db,
                    tenant_id=tenant_id,
                    run_id=run_id,
                    event_type="simulation.failed",
                    status="failed",
                    message=run.last_error,
                    correlation_id=corr_id,
                )
                db.commit()
                return

            if run.twin_id is None:
                ws = DigitalTwinManager().create_workspace_from_snapshot(
                    db,
                    tenant_id=tenant_id,
                    snapshot_id=run.snapshot_id,
                    business_configuration_version_id=run.business_configuration_version_id,
                    campaign_version_id=run.campaign_version_id,
                    name=f"SimRun-{str(run.id)[:8]}",
                    seed=run.seed,
                    created_by_user_id=run.created_by_user_id,
                )
                run.twin_id = ws.id

            run.status = "running"
            run.worker_id = self.worker_id
            if run.started_at is None:
                run.started_at = utc_now()
            self._emit_event(
                db,
                tenant_id=tenant_id,
                run_id=run_id,
                event_type="simulation.running",
                status="running",
                message=f"Worker {self.worker_id} started simulation execution.",
                correlation_id=corr_id,
                payload={"twin_id": str(run.twin_id), "retry_count": run.retry_count},
            )
            db.commit()

            # Load scenario payloads map
            scenario_payloads = self._load_scenario_payloads(db, tenant_id, cfg.scenario_ids)
            twin_id = run.twin_id
            assert twin_id is not None
        except Exception as exc:
            db.rollback()
            self._handle_worker_failure(
                tenant_id=tenant_id, run_id=run_id, exc=exc, corr_id=corr_id
            )
            return
        finally:
            db.close()

        # Execute pending actor batches cleanly
        try:
            self._execute_batches(
                tenant_id=tenant_id,
                run_id=run_id,
                twin_id=twin_id,
                scenario_payloads=scenario_payloads,
                max_total_steps=cfg.max_total_steps,
                corr_id=corr_id,
            )
        except Exception as exc:
            self._handle_worker_failure(
                tenant_id=tenant_id, run_id=run_id, exc=exc, corr_id=corr_id
            )

    def _load_scenario_payloads(
        self, db: Session, tenant_id: uuid.UUID, scenario_ids: list[str]
    ) -> dict[uuid.UUID, ScenarioPayload]:
        out: dict[uuid.UUID, ScenarioPayload] = {}
        for sid_str in scenario_ids:
            sid = uuid.UUID(str(sid_str))
            sc = db.scalar(
                select(ScenarioDefinition).where(
                    ScenarioDefinition.id == sid,
                    ScenarioDefinition.tenant_id == tenant_id,
                )
            )
            if sc is None or sc.active_version_id is None:
                raise RuntimeError(f"Scenario '{sid_str}' has no active version.")
            ver = db.scalar(
                select(ScenarioVersion).where(
                    ScenarioVersion.id == sc.active_version_id,
                    ScenarioVersion.tenant_id == tenant_id,
                )
            )
            if ver is None or ver.status != "validated":
                raise RuntimeError(f"Scenario '{sid_str}' is not validated.")
            out[sid] = ScenarioPayload.model_validate(ver.scenario_payload)
        return out

    def _execute_batches(
        self,
        *,
        tenant_id: uuid.UUID,
        run_id: uuid.UUID,
        twin_id: uuid.UUID,
        scenario_payloads: dict[uuid.UUID, ScenarioPayload],
        max_total_steps: int,
        corr_id: str,
    ) -> None:
        engine = TransactionEngine(session_factory=self._tenant_session_factory(tenant_id))
        twin_mgr = DigitalTwinManager()
        batch_num = 0

        while True:
            db = self._open_tenant_session(tenant_id)
            try:
                run = db.scalar(
                    select(SimulationRun).where(
                        SimulationRun.id == run_id,
                        SimulationRun.tenant_id == tenant_id,
                    )
                )
                if run is None:
                    return
                if run.status == "pausing":
                    self._finalize_pause(db, twin_mgr, run, twin_id, corr_id)
                    db.commit()
                    return
                if run.status == "cancelling":
                    self._finalize_cancellation(db, run, corr_id)
                    db.commit()
                    return

                pending_actors = list(
                    db.scalars(
                        select(SimulationActorInstance)
                        .where(
                            SimulationActorInstance.simulation_run_id == run_id,
                            SimulationActorInstance.tenant_id == tenant_id,
                            SimulationActorInstance.status == "pending",
                        )
                        .order_by(SimulationActorInstance.journey_index.asc())
                        .limit(max(1, run.concurrency_level))
                    ).all()
                )
                if not pending_actors:
                    break

                if run.transaction_count >= max_total_steps:
                    for actor in pending_actors:
                        actor.status = "cancelled"
                        actor.error_message = "Stopped at max_total_steps cap."
                    break

                batch_num += 1
                if self._step_hook is not None:
                    self._step_hook(run, batch_num)

                now = utc_now()
                for actor in pending_actors:
                    actor.status = "running"
                    actor.started_at = now
                run.active_journeys = len(pending_actors)
                batch_specs = [
                    (
                        actor.id,
                        actor.scenario_id,
                        actor.journey_index,
                        actor.actor_key,
                        actor.channel_type,
                        actor.location_code,
                    )
                    for actor in pending_actors
                ]
                db.commit()
            finally:
                db.close()

            # Execute this batch concurrently across separate threads/sessions
            barrier = (
                threading.Barrier(len(batch_specs), timeout=10.0)
                if len(batch_specs) > 1
                else None
            )

            def run_actor(
                spec: tuple[uuid.UUID, uuid.UUID, int, str, str, str | None],
                sync_barrier: threading.Barrier | None = barrier,
            ) -> tuple[uuid.UUID, str, int, int, int, str | None]:
                actor_id, sc_id, j_idx, actor_key, ch_type, loc_code = spec
                payload = scenario_payloads[sc_id]
                plan = payload.actor_journeys[j_idx % len(payload.actor_journeys)]
                steps = sorted(plan.steps, key=lambda s: s.step_order)
                if sync_barrier is not None:
                    sync_barrier.wait()

                ok_tx = 0
                rej_tx = 0
                done_steps = 0
                prev_trace: str | None = None
                try:
                    for step in steps:
                        req_ch: ChannelType = (
                            step.channel_type
                            if ch_type not in {"online", "pos", "marketplace"}
                            else ch_type  # type: ignore[assignment]
                        )
                        params: dict[str, Any] = {
                            k: (str(v) if not isinstance(v, (str, int, bool)) else v)
                            for k, v in step.parameters.items()
                        }
                        req = CommandRequest(
                            command_name=step.command,
                            actor_key=actor_key,
                            channel_type=req_ch,
                            location_code=loc_code or step.location_code,
                            parameters=params,
                            idempotency_key=(
                                f"{run_id}:{actor_key}:{step.step_order}:{step.idempotency_key}"
                                if step.idempotency_key
                                else None
                            ),
                            run_id=run_id,
                            scenario_id=sc_id,
                            correlation_id=corr_id,
                            causation_id=prev_trace,
                        )
                        res = engine.execute(tenant_id=tenant_id, twin_id=twin_id, request=req)
                        prev_trace = str(res.trace_id)
                        done_steps += 1
                        if res.result_status == "success":
                            ok_tx += 1
                        elif res.result_status == "rejected":
                            rej_tx += 1
                    return actor_id, "completed", done_steps, ok_tx, rej_tx, None
                except Exception as exc:  # pragma: no cover - defensive actor guard
                    return actor_id, "failed", done_steps, ok_tx, rej_tx, str(exc)

            with ThreadPoolExecutor(max_workers=len(batch_specs)) as pool:
                batch_outcomes = list(pool.map(run_actor, batch_specs))

            db = self._open_tenant_session(tenant_id)
            try:
                run = db.scalar(
                    select(SimulationRun).where(
                        SimulationRun.id == run_id,
                        SimulationRun.tenant_id == tenant_id,
                    )
                )
                if run is None:
                    return
                for a_id, a_status, steps_done, ok_cnt, rej_cnt, err_msg in batch_outcomes:
                    actor_row = db.get(SimulationActorInstance, a_id)
                    if actor_row is not None:
                        actor_row.status = a_status
                        actor_row.steps_completed = steps_done
                        actor_row.completed_at = utc_now()
                        actor_row.error_message = err_msg
                    if a_status == "completed":
                        run.completed_journeys += 1
                    else:
                        run.failed_journeys += 1
                    run.transaction_count += ok_cnt + rej_cnt
                    run.succeeded_transactions += ok_cnt
                    run.rejected_transactions += rej_cnt

                run.active_journeys = 0
                state_hash = twin_mgr.compute_state_hash(
                    db, tenant_id=tenant_id, twin_id=twin_id
                )
                db.add(
                    SimulationCheckpoint(
                        tenant_id=tenant_id,
                        simulation_run_id=run_id,
                        completed_journey_index=run.completed_journeys + run.failed_journeys,
                        state_hash=state_hash,
                        checkpoint_payload={
                            "completed_journeys": run.completed_journeys,
                            "failed_journeys": run.failed_journeys,
                            "transaction_count": run.transaction_count,
                        },
                    )
                )
                self._emit_event(
                    db,
                    tenant_id=tenant_id,
                    run_id=run_id,
                    event_type="simulation.progress",
                    status=run.status,
                    message=(
                        f"Completed {run.completed_journeys}/{run.total_journeys} journeys "
                        f"({run.transaction_count} tx)."
                    ),
                    correlation_id=corr_id,
                    payload={
                        "completed_journeys": run.completed_journeys,
                        "failed_journeys": run.failed_journeys,
                        "transaction_count": run.transaction_count,
                        "state_hash": state_hash,
                    },
                )
                db.commit()
            finally:
                db.close()

        # Finalize: check pause/cancel before invariant audit
        db = self._open_tenant_session(tenant_id)
        try:
            run = db.scalar(
                select(SimulationRun).where(
                    SimulationRun.id == run_id,
                    SimulationRun.tenant_id == tenant_id,
                )
            )
            if run is None:
                return
            if run.status == "pausing":
                self._finalize_pause(db, twin_mgr, run, twin_id, corr_id)
                db.commit()
                return
            if run.status == "cancelling":
                self._finalize_cancellation(db, run, corr_id)
                db.commit()
                return

            bundle = InvariantAuditor().audit_twin(
                db,
                tenant_id=tenant_id,
                twin_id=twin_id,
                created_by_user_id=run.created_by_user_id,
            )
            enrich_findings_for_audit(
                db,
                tenant_id=tenant_id,
                twin_id=twin_id,
                findings=bundle.findings,
                simulation_run_id=run.id,
                campaign_version_id=run.campaign_version_id,
            )
            sev_counts = Counter(f.severity for f in bundle.findings)
            run.audit_run_id = bundle.audit_run.id
            run.invariant_passed_count = bundle.audit_run.passed_count
            run.invariant_failed_count = bundle.audit_run.failed_count
            run.invariant_unverified_count = bundle.audit_run.unverified_count
            run.findings_by_severity = dict(sev_counts)
            run.active_journeys = 0
            run.status = "completed"
            run.completed_at = utc_now()
            self._emit_event(
                db,
                tenant_id=tenant_id,
                run_id=run_id,
                event_type="simulation.completed",
                status="completed",
                message=(
                    f"Simulation completed: {bundle.audit_run.passed_count} passed, "
                    f"{bundle.audit_run.failed_count} failed, "
                    f"{bundle.audit_run.unverified_count} unverified."
                ),
                correlation_id=corr_id,
                payload={
                    "audit_run_id": str(bundle.audit_run.id),
                    "overall_status": bundle.audit_run.overall_status,
                    "findings_by_severity": dict(sev_counts),
                },
            )
            db.commit()
        finally:
            db.close()

    def _finalize_pause(
        self,
        db: Session,
        twin_mgr: DigitalTwinManager,
        run: SimulationRun,
        twin_id: uuid.UUID,
        corr_id: str,
    ) -> None:
        run.status = "paused"
        run.active_journeys = 0
        state_hash = twin_mgr.compute_state_hash(
            db, tenant_id=run.tenant_id, twin_id=twin_id
        )
        db.add(
            SimulationCheckpoint(
                tenant_id=run.tenant_id,
                simulation_run_id=run.id,
                completed_journey_index=run.completed_journeys + run.failed_journeys,
                state_hash=state_hash,
                checkpoint_payload={"paused": True},
            )
        )
        self._emit_event(
            db,
            tenant_id=run.tenant_id,
            run_id=run.id,
            event_type="simulation.paused",
            status="paused",
            message="Simulation paused cleanly at checkpoint.",
            correlation_id=corr_id,
        )

    def _finalize_cancellation(
        self, db: Session, run: SimulationRun, corr_id: str
    ) -> None:
        pending = list(
            db.scalars(
                select(SimulationActorInstance).where(
                    SimulationActorInstance.simulation_run_id == run.id,
                    SimulationActorInstance.tenant_id == run.tenant_id,
                    SimulationActorInstance.status.in_(["pending", "running"]),
                )
            ).all()
        )
        for actor in pending:
            actor.status = "cancelled"
        run.status = "cancelled"
        run.active_journeys = 0
        run.completed_at = utc_now()
        self._emit_event(
            db,
            tenant_id=run.tenant_id,
            run_id=run.id,
            event_type="simulation.cancelled",
            status="cancelled",
            message="Simulation cancelled cleanly.",
            correlation_id=corr_id,
        )

    def _handle_worker_failure(
        self,
        *,
        tenant_id: uuid.UUID,
        run_id: uuid.UUID,
        exc: Exception,
        corr_id: str,
    ) -> None:
        logger.warning(
            "simulation.worker.failure",
            run_id=str(run_id),
            error_type=type(exc).__name__,
            error=str(exc),
        )
        db = self._open_tenant_session(tenant_id)
        try:
            run = db.scalar(
                select(SimulationRun).where(
                    SimulationRun.id == run_id,
                    SimulationRun.tenant_id == tenant_id,
                )
            )
            if run is None:
                return
            # Reset in-flight running actors back to pending for clean retry
            running_actors = list(
                db.scalars(
                    select(SimulationActorInstance).where(
                        SimulationActorInstance.simulation_run_id == run_id,
                        SimulationActorInstance.tenant_id == tenant_id,
                        SimulationActorInstance.status == "running",
                    )
                ).all()
            )
            for actor in running_actors:
                actor.status = "pending"

            run.active_journeys = 0
            run.retry_count += 1
            run.last_error = f"{type(exc).__name__}: {exc}"

            if run.retry_count <= run.max_retries:
                run.status = "queued"
                self._emit_event(
                    db,
                    tenant_id=tenant_id,
                    run_id=run_id,
                    event_type="simulation.worker_retry",
                    status="queued",
                    message=(
                        f"Worker error ({run.retry_count}/{run.max_retries}); "
                        f"re-queued from checkpoint: {exc}"
                    ),
                    correlation_id=corr_id,
                )
                db.commit()
                if self._job_queue is not None:
                    self._job_queue.enqueue(
                        SimulationJob(
                            tenant_id=tenant_id,
                            run_id=run_id,
                            correlation_id=corr_id,
                            enqueued_at=datetime.now(UTC).isoformat(),
                        )
                    )
            else:
                run.status = "failed"
                run.completed_at = utc_now()
                self._emit_event(
                    db,
                    tenant_id=tenant_id,
                    run_id=run_id,
                    event_type="simulation.failed",
                    status="failed",
                    message=f"Simulation failed after {run.max_retries} retries: {exc}",
                    correlation_id=corr_id,
                )
                db.commit()
        finally:
            db.close()
