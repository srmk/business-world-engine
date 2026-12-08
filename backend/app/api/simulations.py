"""FastAPI endpoints for creating, running, monitoring, cancelling, & inspecting simulations."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import DatabaseManager, get_db_manager, get_db_session
from backend.app.domains.simulation.runtime import (
    SimulationOrchestrator,
    SimulationRuntimeManager,
)
from backend.app.domains.simulation.schemas import (
    CreateSimulationRequest,
    FindingResponse,
    InvariantCheckResultResponse,
    PrivateAgentReasoningResponse,
    PublicSimulationEventResponse,
    RiskBreakdownResponse,
    RunSimulationRequest,
    ShopperActivityResponse,
    SimulationResultsResponse,
    SimulationStatusResponse,
    SimulationSummaryResponse,
    StartSimulationRequest,
    VerdictResponse,
)
from backend.app.events.bus import AsyncEventBus
from backend.app.schemas.response import ApiResponse, ok_response

simulations_router = APIRouter(prefix="/simulations", tags=["simulations"])

_TERMINAL_STREAM_EVENTS = {"simulation.completed", "simulation.failed", "simulation.cancelled"}


def get_simulation_orchestrator(
    request: Request,
    db_manager: Annotated[DatabaseManager, Depends(get_db_manager)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SimulationOrchestrator:
    """Inject SimulationOrchestrator backed by app-scoped EventBus and RuntimeManager."""
    event_bus: AsyncEventBus = request.app.state.event_bus
    runtime_manager: SimulationRuntimeManager = request.app.state.simulation_manager
    return SimulationOrchestrator(
        db_manager=db_manager,
        settings=settings,
        event_bus=event_bus,
        runtime_manager=runtime_manager,
    )


@simulations_router.post(
    "",
    response_model=ApiResponse[SimulationSummaryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a 20-shopper simulation run (CREATED)",
)
async def create_simulation(
    payload: CreateSimulationRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[SimulationSummaryResponse]:
    data = await orchestrator.create_simulation(db, payload)
    return ok_response(request, data)


@simulations_router.post(
    "/start",
    response_model=ApiResponse[SimulationSummaryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create and immediately start a simulation run",
)
async def create_and_start_simulation(
    payload: StartSimulationRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[SimulationSummaryResponse]:
    create_req = CreateSimulationRequest.model_validate(
        payload.model_dump(exclude={"execute_in_background"})
    )
    created = await orchestrator.create_simulation(db, create_req)
    correlation_id = getattr(request.state, "correlation_id", None)
    started = await orchestrator.start_simulation(
        created.id,
        execute_in_background=payload.execute_in_background,
        correlation_id=correlation_id,
    )
    return ok_response(request, started)


@simulations_router.post(
    "/{simulation_id}/run",
    response_model=ApiResponse[SimulationSummaryResponse],
    summary="Execute the full simulation orchestration pipeline",
)
async def run_simulation(
    simulation_id: uuid.UUID,
    request: Request,
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
    payload: RunSimulationRequest | None = None,
) -> ApiResponse[SimulationSummaryResponse]:
    req = payload or RunSimulationRequest()
    correlation_id = getattr(request.state, "correlation_id", None)
    data = await orchestrator.start_simulation(
        simulation_id,
        execute_in_background=req.execute_in_background,
        correlation_id=correlation_id,
    )
    return ok_response(request, data)


@simulations_router.post(
    "/{simulation_id}/cancel",
    response_model=ApiResponse[SimulationSummaryResponse],
    summary="Cancel a running or queued simulation cleanly",
)
async def cancel_simulation(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[SimulationSummaryResponse]:
    data = await orchestrator.cancel_simulation(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "",
    response_model=ApiResponse[list[SimulationSummaryResponse]],
    summary="List simulation runs",
)
async def list_simulations(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[list[SimulationSummaryResponse]]:
    data = await orchestrator.list_simulations(db)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}",
    response_model=ApiResponse[SimulationSummaryResponse],
    summary="Get full simulation details and all shopper sessions",
)
async def get_simulation(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[SimulationSummaryResponse]:
    data = await orchestrator.get_simulation(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/status",
    response_model=ApiResponse[SimulationStatusResponse],
    summary="Retrieve simulation lifecycle status, progress, verdict, and shopper state counts",
)
async def get_simulation_status(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[SimulationStatusResponse]:
    data = await orchestrator.get_simulation_status(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/shoppers",
    response_model=ApiResponse[list[ShopperActivityResponse]],
    summary="Retrieve per-shopper activity across the simulation cohort",
)
async def list_shopper_activity(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[list[ShopperActivityResponse]]:
    data = await orchestrator.list_shopper_activity(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/checks",
    response_model=ApiResponse[list[InvariantCheckResultResponse]],
    summary="Retrieve all 4 deterministic mandatory safety check results",
)
async def list_simulation_safety_checks(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[list[InvariantCheckResultResponse]]:
    data = await orchestrator.list_safety_checks(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/findings",
    response_model=ApiResponse[list[FindingResponse]],
    summary="Retrieve deterministic invariant failure findings and Gemini explanations",
)
async def list_simulation_findings(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[list[FindingResponse]]:
    data = await orchestrator.list_findings(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/verdict",
    response_model=ApiResponse[VerdictResponse],
    summary="Retrieve deterministic launch verdict summary and counts",
)
async def get_simulation_verdict(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[VerdictResponse]:
    data = await orchestrator.get_simulation_verdict(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/risk",
    response_model=ApiResponse[RiskBreakdownResponse],
    summary="Retrieve configurable financial exposure calculation breakdown & assumptions",
)
async def get_simulation_risk(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[RiskBreakdownResponse]:
    data = await orchestrator.get_simulation_risk(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/results",
    response_model=ApiResponse[SimulationResultsResponse],
    summary="Retrieve final simulation report, deterministic verdict, & financial exposure",
)
async def get_simulation_results(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[SimulationResultsResponse]:
    data = await orchestrator.get_final_results(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/events",
    response_model=ApiResponse[list[PublicSimulationEventResponse]],
    summary="Retrieve sanitized simulation event feed (excludes internal LLM reasoning)",
)
async def list_public_simulation_events(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[list[PublicSimulationEventResponse]]:
    data = await orchestrator.list_public_events(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/reasoning",
    response_model=ApiResponse[list[PrivateAgentReasoningResponse]],
    summary="Get internal agent reasoning logs kept separate from the public event feed",
)
async def list_private_reasoning_logs(
    simulation_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    orchestrator: Annotated[SimulationOrchestrator, Depends(get_simulation_orchestrator)],
) -> ApiResponse[list[PrivateAgentReasoningResponse]]:
    data = await orchestrator.list_private_reasoning_logs(db, simulation_id)
    return ok_response(request, data)


@simulations_router.get(
    "/{simulation_id}/stream",
    summary="Stream public simulation events over SSE with replay support",
)
async def stream_simulation_events(
    simulation_id: uuid.UUID,
    request: Request,
    since_sequence: int = Query(default=0, ge=0),
) -> StreamingResponse:
    event_bus: AsyncEventBus = request.app.state.event_bus
    topic = str(simulation_id)
    queue = event_bus.subscribe(topic)
    backlog = event_bus.get_history(topic, since_sequence=since_sequence)

    async def _event_generator() -> AsyncIterator[str]:
        last_sent_seq = since_sequence
        try:
            for missed in backlog:
                seq = missed.sequence_num or 0
                if seq > last_sent_seq:
                    last_sent_seq = seq
                payload_json = json.dumps(missed.model_dump(mode="json"))
                yield f"event: {missed.event_type}\ndata: {payload_json}\n\n"
                if missed.event_type in _TERMINAL_STREAM_EVENTS:
                    return

            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=1.0)
                    seq = event.sequence_num or 0
                    if seq and seq <= last_sent_seq:
                        continue
                    last_sent_seq = seq
                    payload_json = json.dumps(event.model_dump(mode="json"))
                    yield f"event: {event.event_type}\ndata: {payload_json}\n\n"
                    if event.event_type in _TERMINAL_STREAM_EVENTS:
                        break
                except TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            event_bus.unsubscribe(topic, queue)

    return StreamingResponse(_event_generator(), media_type="text/event-stream")
