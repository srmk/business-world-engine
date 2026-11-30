"""HTTP & SSE endpoints for simulation campaign orchestration and live monitoring."""

import json
import time
import uuid
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import DatabaseManager, get_db_manager, get_db_session
from backend.app.infrastructure.redis.client import RedisManager, get_redis_manager
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission
from backend.app.modules.simulations.models import SimulationEvent, SimulationRun
from backend.app.modules.simulations.schemas import (
    SimulationCreateRequest,
    SimulationEventResponse,
    SimulationRunDetailResponse,
    SimulationRunResponse,
)
from backend.app.modules.simulations.services import TERMINAL_STATES, SimulationService
from backend.app.workers.queue import RedisSimulationQueue, SimulationJobQueue

router = APIRouter(prefix="/simulations", tags=["simulations"])


def get_simulation_job_queue(
    redis_manager: Annotated[RedisManager, Depends(get_redis_manager)],
) -> SimulationJobQueue:
    """Resolve the Redis-backed simulation job queue (overridable in tests)."""
    return RedisSimulationQueue(redis_manager.client)


@router.get("", response_model=list[SimulationRunResponse], summary="List simulation runs")
def list_simulations(
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[SimulationRunResponse]:
    return SimulationService(db).list_runs(auth)


@router.post(
    "",
    response_model=SimulationRunDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create and validate a simulation campaign configuration and run",
)
def create_simulation(
    payload: SimulationCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    job_queue: Annotated[SimulationJobQueue, Depends(get_simulation_job_queue)],
) -> SimulationRunDetailResponse:
    return SimulationService(db, job_queue=job_queue).create_simulation(auth, payload)


@router.get(
    "/{run_id}",
    response_model=SimulationRunDetailResponse,
    summary="Get live status, metrics, actors, and timeline events for a simulation run",
)
def get_simulation(
    run_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> SimulationRunDetailResponse:
    return SimulationService(db).get_run_detail(auth, run_id)


@router.post(
    "/{run_id}/start",
    response_model=SimulationRunDetailResponse,
    summary="Validate and enqueue a draft simulation run (idempotent)",
)
def start_simulation(
    run_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:execute"))],
    db: Annotated[Session, Depends(get_db_session)],
    job_queue: Annotated[SimulationJobQueue, Depends(get_simulation_job_queue)],
) -> SimulationRunDetailResponse:
    return SimulationService(db, job_queue=job_queue).start_run(auth, run_id)


@router.post(
    "/{run_id}/pause",
    response_model=SimulationRunDetailResponse,
    summary="Pause a queued or running simulation safely (idempotent)",
)
def pause_simulation(
    run_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:execute"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> SimulationRunDetailResponse:
    return SimulationService(db).pause_run(auth, run_id)


@router.post(
    "/{run_id}/resume",
    response_model=SimulationRunDetailResponse,
    summary="Resume a paused simulation from its latest checkpoint (idempotent)",
)
def resume_simulation(
    run_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:execute"))],
    db: Annotated[Session, Depends(get_db_session)],
    job_queue: Annotated[SimulationJobQueue, Depends(get_simulation_job_queue)],
) -> SimulationRunDetailResponse:
    return SimulationService(db, job_queue=job_queue).resume_run(auth, run_id)


@router.post(
    "/{run_id}/cancel",
    response_model=SimulationRunDetailResponse,
    summary="Cancel an active or queued simulation cleanly (idempotent)",
)
def cancel_simulation(
    run_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:execute"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> SimulationRunDetailResponse:
    return SimulationService(db).cancel_run(auth, run_id)


@router.get(
    "/{run_id}/events",
    response_model=list[SimulationEventResponse],
    summary="Get persisted monitoring timeline events for a simulation run",
)
def list_simulation_events(
    run_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[SimulationEventResponse]:
    return SimulationService(db).list_events(auth, run_id)


@router.get(
    "/{run_id}/stream",
    summary="Stream persisted simulation progress and events over Server-Sent Events (SSE)",
)
def stream_simulation(
    run_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("simulations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
    max_polls: Annotated[int, Query(ge=1, le=200)] = 20,
    poll_interval_ms: Annotated[int, Query(ge=20, le=2000)] = 250,
) -> StreamingResponse:
    # Validate tenant ownership upfront
    SimulationService(db).get_run_detail(auth, run_id)

    def event_generator() -> Iterator[str]:
        seen_event_ids: set[uuid.UUID] = set()
        for idx in range(max_polls):
            poll_db = db_manager.session()
            try:
                run = poll_db.scalar(
                    select(SimulationRun).where(
                        SimulationRun.id == run_id,
                        SimulationRun.tenant_id == auth.tenant_id,
                    )
                )
                if run is None:
                    break
                events = list(
                    poll_db.scalars(
                        select(SimulationEvent)
                        .where(
                            SimulationEvent.simulation_run_id == run_id,
                            SimulationEvent.tenant_id == auth.tenant_id,
                        )
                        .order_by(SimulationEvent.created_at.asc())
                    ).all()
                )
                for ev in events:
                    if ev.id not in seen_event_ids:
                        seen_event_ids.add(ev.id)
                        frame = {
                            "type": "event",
                            "event_id": str(ev.id),
                            "event_type": ev.event_type,
                            "status": ev.status,
                            "message": ev.message,
                            "payload": ev.payload,
                            "created_at": ev.created_at.isoformat(),
                        }
                        yield f"event: simulation_event\ndata: {json.dumps(frame)}\n\n"

                snap = {
                    "type": "snapshot",
                    "run_id": str(run.id),
                    "status": run.status,
                    "total_journeys": run.total_journeys,
                    "active_journeys": run.active_journeys,
                    "completed_journeys": run.completed_journeys,
                    "failed_journeys": run.failed_journeys,
                    "transaction_count": run.transaction_count,
                    "invariant_passed_count": run.invariant_passed_count,
                    "invariant_failed_count": run.invariant_failed_count,
                    "findings_by_severity": run.findings_by_severity,
                }
                yield f"event: simulation_status\ndata: {json.dumps(snap)}\n\n"
                if run.status in TERMINAL_STATES:
                    break
            finally:
                poll_db.close()

            if idx < max_polls - 1:
                time.sleep(poll_interval_ms / 1000.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
