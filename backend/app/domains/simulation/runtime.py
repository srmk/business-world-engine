"""Central AsyncIO 20-shopper simulation orchestration engine and full lifecycle pipeline."""

import asyncio
import random
import uuid
from collections import Counter
from decimal import Decimal
from typing import Any, Literal

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.ai.agents.shopper_runtime_agent import (
    AutonomousShopperAgent,
    ShopperRuntimeContext,
    ShopperSessionState,
)
from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.service import GeminiIntelligenceService
from backend.app.core.config import Settings
from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.database.base import utc_now
from backend.app.database.session import DatabaseManager
from backend.app.domains.agents.models import (
    Shopper,
    ShopperCohortConfiguration,
    ShopperPersona,
)
from backend.app.domains.agents.schemas import ShopperPopulationConfiguration
from backend.app.domains.agents.service import GeneratePersonaCohortRequest, ShopperCohortService
from backend.app.domains.carts.models import Cart
from backend.app.domains.inventory.models import Inventory
from backend.app.domains.orders.models import Order
from backend.app.domains.products.models import Product
from backend.app.domains.products.service import ProductService
from backend.app.domains.promotions.models import Campaign, CampaignRule, Coupon, Promotion
from backend.app.domains.reporting.models import SimulationReport
from backend.app.domains.reporting.service import SimulationReportingService
from backend.app.domains.retailers.lookup import (
    DEFAULT_RETAILER_CODE,
    resolve_retailer,
    resolve_store,
)
from backend.app.domains.returns.models import ReturnRecord
from backend.app.domains.risk.models import AppliedFix
from backend.app.domains.risk.service import (
    ExposureAssumptionsConfig,
    RiskAssessmentService,
)
from backend.app.domains.safety.models import BusinessInvariant, Finding
from backend.app.domains.safety.service import SafetyEvaluationService
from backend.app.domains.simulation.models import (
    AgentReasoningLog,
    ShopperSessionRecord,
    Simulation,
    SimulationEvent,
)
from backend.app.domains.simulation.modes import SimulationLifecycleStatus, SimulationMode
from backend.app.domains.simulation.schemas import (
    CreateSimulationRequest,
    FindingResponse,
    InvariantCheckResultResponse,
    PrivateAgentReasoningResponse,
    PublicSimulationEventResponse,
    RiskBreakdownResponse,
    ShopperActivityResponse,
    ShopperSessionResponse,
    SimulationResultsResponse,
    SimulationStatusResponse,
    SimulationSummaryResponse,
    VerdictResponse,
)
from backend.app.domains.verdict.service import ReadinessVerdictService
from backend.app.events.bus import AsyncEventBus
from backend.app.events.publisher import ReliableEventPublisher

logger = structlog.get_logger(__name__)

_ACTIVE_RUN_STATES = {
    SimulationLifecycleStatus.INITIALIZING.value,
    SimulationLifecycleStatus.RUNNING.value,
    SimulationLifecycleStatus.ANALYZING.value,
}


class SimulationRuntimeManager:
    """Manages active AsyncIO simulation tasks, cancellation tokens, and lifecycle cleanup."""

    def __init__(self) -> None:
        self._cancel_events: dict[uuid.UUID, asyncio.Event] = {}
        self._tasks: dict[uuid.UUID, asyncio.Task[SimulationSummaryResponse]] = {}

    def register_cancel_event(self, simulation_id: uuid.UUID) -> asyncio.Event:
        ev = asyncio.Event()
        self._cancel_events[simulation_id] = ev
        return ev

    def register_task(
        self, simulation_id: uuid.UUID, task: asyncio.Task[SimulationSummaryResponse]
    ) -> None:
        self._tasks[simulation_id] = task

        def _cleanup(_t: asyncio.Task[SimulationSummaryResponse]) -> None:
            self._tasks.pop(simulation_id, None)
            self._cancel_events.pop(simulation_id, None)

        task.add_done_callback(_cleanup)

    def request_cancel(self, simulation_id: uuid.UUID) -> bool:
        """Signal cooperative cancellation to an active simulation run."""
        ev = self._cancel_events.get(simulation_id)
        if ev is not None:
            ev.set()
            return True
        return False

    def get_task(self, simulation_id: uuid.UUID) -> asyncio.Task[SimulationSummaryResponse] | None:
        return self._tasks.get(simulation_id)

    async def shutdown(self) -> None:
        """Cancel all running background simulations cleanly during app shutdown."""
        for sim_id in list(self._cancel_events.keys()):
            self.request_cancel(sim_id)
        active_tasks = list(self._tasks.values())
        for task in active_tasks:
            task.cancel()
        if active_tasks:
            await asyncio.gather(*active_tasks, return_exceptions=True)


class SimulationOrchestrator:
    """Central engine coordinating shoppers, channels, safety invariants, risk, AI, & verdict."""

    def __init__(
        self,
        *,
        db_manager: DatabaseManager,
        settings: Settings,
        event_bus: AsyncEventBus,
        runtime_manager: SimulationRuntimeManager,
        gemini_client: GeminiClient | None = None,
    ) -> None:
        self.db_manager = db_manager
        self.settings = settings
        self.event_bus = event_bus
        self.publisher = ReliableEventPublisher(event_bus)
        self.runtime_manager = runtime_manager
        self.gemini_client = gemini_client or GeminiClient(GeminiConfig.from_settings(settings))

    async def create_simulation(
        self,
        session: AsyncSession,
        payload: CreateSimulationRequest,
        *,
        retailer_code: str = DEFAULT_RETAILER_CODE,
    ) -> SimulationSummaryResponse:
        """Step 1: Persist Simulation record (CREATED) and 20 ShopperSessionRecord rows."""
        retailer = await resolve_retailer(session, retailer_code)
        stored_population = await session.scalar(
            select(ShopperCohortConfiguration).where(
                ShopperCohortConfiguration.retailer_id == retailer.id
            )
        )
        if stored_population is not None:
            population = ShopperPopulationConfiguration.model_validate(
                stored_population.configuration
            )
            payload = payload.model_copy(
                update={
                    "shopper_count": population.total_shoppers,
                    "max_tool_calls_per_shopper": (
                        population.simulation_settings.max_tool_calls_per_shopper
                    ),
                    "concurrency_level": population.simulation_settings.concurrency_level,
                    "seed": population.simulation_settings.seed,
                    "reset_sandbox_state": (
                        population.simulation_settings.reset_sandbox_state
                    ),
                }
            )
        campaign = await self._resolve_campaign(session, retailer.id, payload.campaign_id)
        shoppers = await self._ensure_cohort_shoppers(
            session, retailer_id=retailer.id, target_count=payload.shopper_count
        )
        ordered_shoppers = self._order_by_seed(shoppers, seed=payload.seed)

        active_mode = self.gemini_client.config.resolve_active_mode()
        sim_name = (
            payload.name.strip()
            if payload.name and payload.name.strip()
            else f"{campaign.name} ({payload.simulation_mode.value})"
        )

        sim = Simulation(
            retailer_id=retailer.id,
            campaign_id=campaign.id,
            name=sim_name,
            status=SimulationLifecycleStatus.CREATED.value,
            current_stage="CREATED",
            progress_pct=5,
            concurrency_level=payload.concurrency_level,
            max_steps=len(ordered_shoppers) * payload.max_tool_calls_per_shopper,
            max_tool_calls_per_shopper=payload.max_tool_calls_per_shopper,
            shopper_timeout_seconds=payload.shopper_timeout_seconds,
            simulation_mode=payload.simulation_mode.value,
            seed=payload.seed,
            reset_sandbox_state=payload.reset_sandbox_state,
            inject_price_anomaly=payload.inject_price_anomaly,
            injected_anomaly_price=payload.injected_anomaly_price,
            risk_assumptions=(
                payload.risk_assumptions.model_dump(mode="json")
                if payload.risk_assumptions is not None
                else {}
            ),
            gemini_mode=active_mode,
            total_events=0,
        )
        session.add(sim)
        await session.flush()

        for shopper, persona in ordered_shoppers:
            configured_channel = shopper.profile.get("assigned_channel")
            if configured_channel not in {"ecommerce", "physical_store"}:
                configured_channel = (
                    "physical_store"
                    if persona.preferred_channel == "physical_store"
                    else "ecommerce"
                )
            channel: Literal["ecommerce", "physical_store"] = configured_channel
            session.add(
                ShopperSessionRecord(
                    simulation_id=sim.id,
                    retailer_id=retailer.id,
                    shopper_id=shopper.id,
                    customer_id=shopper.customer_id or shopper.handle,
                    persona_type=persona.persona_type,
                    active_channel=channel,
                    status="pending",
                    tool_calls_count=0,
                    goal_completed=False,
                    completion_summary="",
                    error_count=0,
                    session_state={},
                )
            )

        await session.commit()
        await self.publisher.publish_persisted_event(
            session,
            simulation_id=sim.id,
            retailer_id=retailer.id,
            event_type="simulation.created",
            command_name="lifecycle_created",
            payload={
                "status": sim.status,
                "stage": "CREATED",
                "simulation_mode": sim.simulation_mode,
                "seed": sim.seed,
                "shoppers_count": len(ordered_shoppers),
            },
            state_after={"status": sim.status, "progress_pct": 5},
            correlation_id=f"sim-{sim.id}-created",
        )
        logger.info(
            "simulation.created",
            simulation_id=str(sim.id),
            campaign_code=campaign.code,
            mode=sim.simulation_mode,
            shoppers_count=len(ordered_shoppers),
            concurrency_level=sim.concurrency_level,
            seed=sim.seed,
        )
        return await self.get_simulation(session, sim.id)

    async def preserve_retest_inputs(
        self,
        session: AsyncSession,
        *,
        source_simulation_id: uuid.UUID,
        retest_simulation_id: uuid.UUID,
        source_sessions: list[ShopperSessionRecord],
    ) -> None:
        """Reuse the original snapshot and shopper assignments for a deterministic retest."""
        source = await session.get(Simulation, source_simulation_id)
        retest = await session.get(Simulation, retest_simulation_id)
        if source is None or retest is None:
            raise NotFoundError(message="The source or retest simulation was not found.")
        if source.retailer_id != retest.retailer_id:
            raise ConflictError(
                message="A retest must use the source simulation's retailer.",
                code="RETEST_RETAILER_MISMATCH",
            )

        await session.execute(
            delete(ShopperSessionRecord).where(
                ShopperSessionRecord.simulation_id == retest_simulation_id
            )
        )
        session.add_all(
            [
                ShopperSessionRecord(
                    simulation_id=retest.id,
                    retailer_id=source.retailer_id,
                    shopper_id=source_session.shopper_id,
                    customer_id=source_session.customer_id,
                    persona_type=source_session.persona_type,
                    active_channel=source_session.active_channel,
                    status="pending",
                    tool_calls_count=0,
                    goal_completed=False,
                    completion_summary="",
                    error_count=0,
                    last_error=None,
                    session_state={},
                )
                for source_session in source_sessions
            ]
        )
        retest.baseline_snapshot = dict(source.baseline_snapshot or {})
        retest.reset_sandbox_state = True
        await session.commit()

    async def start_simulation(
        self,
        simulation_id: uuid.UUID,
        *,
        execute_in_background: bool = False,
        correlation_id: str | None = None,
    ) -> SimulationSummaryResponse:
        """Execute Steps 2-13 of a CREATED simulation synchronously or in background."""
        async with self.db_manager.session() as session:
            sim = await session.scalar(
                select(Simulation)
                .options(selectinload(Simulation.sessions))
                .where(Simulation.id == simulation_id)
            )
            if sim is None:
                raise NotFoundError(
                    message=f"Simulation '{simulation_id}' not found.",
                    code="SIMULATION_NOT_FOUND",
                )
            if sim.status in _ACTIVE_RUN_STATES:
                raise ConflictError(
                    message=f"Simulation '{simulation_id}' is already {sim.status}.",
                    code="SIMULATION_ALREADY_RUNNING",
                )
            if sim.status == SimulationLifecycleStatus.COMPLETED.value:
                return self._to_summary(sim)

            sim.status = SimulationLifecycleStatus.INITIALIZING.value
            sim.current_stage = "INITIALIZING"
            sim.progress_pct = 10
            sim.started_at = utc_now()
            await session.commit()

        cancel_event = self.runtime_manager.register_cancel_event(simulation_id)
        corr = correlation_id or str(uuid.uuid4())

        if execute_in_background:
            task = asyncio.create_task(
                self._execute_simulation(
                    simulation_id=simulation_id,
                    cancel_event=cancel_event,
                    correlation_id=corr,
                )
            )
            self.runtime_manager.register_task(simulation_id, task)
            async with self.db_manager.session() as check_session:
                return await self.get_simulation(check_session, simulation_id)

        try:
            return await self._execute_simulation(
                simulation_id=simulation_id,
                cancel_event=cancel_event,
                correlation_id=corr,
            )
        finally:
            self.runtime_manager._cancel_events.pop(simulation_id, None)

    async def cancel_simulation(
        self,
        session: AsyncSession,
        simulation_id: uuid.UUID,
    ) -> SimulationSummaryResponse:
        """Request cooperative cancellation cleanly in CREATED/INITIALIZING/RUNNING/ANALYZING."""
        sim = await session.scalar(
            select(Simulation)
            .execution_options(populate_existing=True)
            .options(selectinload(Simulation.sessions))
            .where(Simulation.id == simulation_id)
        )
        if sim is None:
            raise NotFoundError(
                message=f"Simulation '{simulation_id}' not found.",
                code="SIMULATION_NOT_FOUND",
            )

        self.runtime_manager.request_cancel(simulation_id)
        cancellable = {SimulationLifecycleStatus.CREATED.value, *_ACTIVE_RUN_STATES}
        if sim.status in cancellable:
            sim.status = SimulationLifecycleStatus.CANCELLED.value
            sim.current_stage = "CANCELLED"
            sim.completed_at = utc_now()
            for sess in sim.sessions:
                if sess.status in {"pending", "running"}:
                    sess.status = "cancelled"
                    sess.completed_at = utc_now()
                    sess.completion_summary = "Cancelled by operator."
            await session.commit()

            await self.publisher.publish_persisted_event(
                session,
                simulation_id=sim.id,
                retailer_id=sim.retailer_id,
                event_type="simulation.cancelled",
                command_name="lifecycle_cancelled",
                status="cancelled",
                payload={"simulation_id": str(simulation_id), "status": "CANCELLED"},
                state_after={"status": "CANCELLED"},
                correlation_id=f"sim-{sim.id}-cancelled",
            )

        return await self.get_simulation(session, simulation_id)

    async def list_simulations(
        self, session: AsyncSession, *, retailer_code: str = DEFAULT_RETAILER_CODE
    ) -> list[SimulationSummaryResponse]:
        retailer = await resolve_retailer(session, retailer_code)
        rows = list(
            (
                await session.scalars(
                    select(Simulation)
                    .options(selectinload(Simulation.sessions))
                    .where(Simulation.retailer_id == retailer.id)
                    .order_by(Simulation.created_at.desc())
                )
            ).all()
        )
        return [self._to_summary(sim) for sim in rows]

    async def get_simulation(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> SimulationSummaryResponse:
        sim = await session.scalar(
            select(Simulation)
            .execution_options(populate_existing=True)
            .options(selectinload(Simulation.sessions))
            .where(Simulation.id == simulation_id)
        )
        if sim is None:
            raise NotFoundError(
                message=f"Simulation '{simulation_id}' not found.",
                code="SIMULATION_NOT_FOUND",
            )
        return self._to_summary(sim)

    async def get_simulation_status(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> SimulationStatusResponse:
        summary = await self.get_simulation(session, simulation_id)
        counts = dict(Counter(s.status for s in summary.sessions))
        campaign = await session.get(Campaign, summary.campaign_id)
        return SimulationStatusResponse(
            id=summary.id,
            name=summary.name,
            campaign_id=summary.campaign_id,
            campaign_name=campaign.name if campaign is not None else None,
            status=summary.status,
            current_stage=summary.current_stage,
            progress_pct=summary.progress_pct,
            simulation_mode=summary.simulation_mode,
            seed=summary.seed,
            verdict=summary.verdict,
            total_events=summary.total_events,
            error_message=summary.error_message,
            shopper_status_counts=counts,
            created_at=summary.created_at,
            started_at=summary.started_at,
            analyzing_at=summary.analyzing_at,
            completed_at=summary.completed_at,
        )

    async def list_shopper_activity(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> list[ShopperActivityResponse]:
        rows = await SimulationReportingService(session).list_shopper_activity(simulation_id)
        items: list[ShopperActivityResponse] = []
        for sess, shopper in rows:
            base = ShopperSessionResponse.model_validate(sess).model_dump()
            items.append(
                ShopperActivityResponse(
                    **base,
                    display_name=shopper.display_name if shopper else sess.customer_id,
                    shopping_objective=shopper.shopping_objective if shopper else "",
                )
            )
        return items

    async def list_findings(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> list[FindingResponse]:
        rows = await SimulationReportingService(session).list_findings_for_simulation(simulation_id)
        return [
            FindingResponse(
                id=f.id,
                simulation_id=f.simulation_id,
                invariant_id=f.invariant_id,
                invariant_code=inv_code,
                severity=f.severity,
                status=f.status,
                title=f.title,
                description=f.description,
                expected_behavior=f.expected_behavior,
                actual_behavior=f.actual_behavior,
                affected_entities=f.affected_entities,
                evidence_event_ids=f.evidence_event_ids,
                ai_explanation=f.ai_explanation,
                created_at=f.created_at,
            )
            for f, inv_code in rows
        ]

    async def list_safety_checks(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> list[InvariantCheckResultResponse]:
        rows = await SimulationReportingService(session).list_check_results_for_simulation(
            simulation_id
        )
        if rows:
            return [InvariantCheckResultResponse.model_validate(row) for row in rows]

        report = await session.scalar(
            select(SimulationReport).where(SimulationReport.simulation_id == simulation_id)
        )
        if report is None:
            return []
        return [
            InvariantCheckResultResponse(
                simulation_id=simulation_id,
                invariant_id=uuid.UUID(str(item["invariant_id"])),
                check_code=str(item["check_code"]),
                invariant_code=str(item["invariant_code"]),
                name=str(item["name"]),
                status=str(item["status"]),
                severity=str(item["severity"]),
                affected_transaction=item.get("affected_transaction"),
                evidence=dict(item.get("evidence") or {}),
                expected_behavior=str(item["expected_behavior"]),
                actual_behavior=str(item["actual_behavior"]),
                evaluated_at=item["evaluated_at"],
            )
            for item in report.invariant_results
        ]

    async def get_final_results(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> SimulationResultsResponse:
        reporting = SimulationReportingService(session)
        report = await reporting.get_final_report(simulation_id)
        findings = await self.list_findings(session, simulation_id)
        payload = dict(report.report_payload or {})
        fin = dict(payload.get("financial_risk", {}) or {})
        return SimulationResultsResponse(
            id=report.id,
            simulation_id=report.simulation_id,
            campaign_id=report.campaign_id,
            simulation_mode=report.simulation_mode,
            seed=report.seed,
            verdict=report.verdict,
            final_verdict=report.verdict,
            verdict_label=report.verdict_label,
            verdict_reasons=report.verdict_reasons,
            policy_version=report.policy_version,
            total_shoppers=report.total_shoppers,
            completed_shoppers=report.completed_shoppers,
            total_events=report.total_events,
            total_orders=report.total_orders,
            total_returns=report.total_returns,
            total_refunds=report.total_refunds,
            channels_covered=report.channels_covered,
            passed_checks=list(payload.get("passed_checks", [])),
            failed_checks=list(payload.get("failed_checks", [])),
            invariant_results=report.invariant_results,
            findings_count=report.findings_count,
            critical_findings_count=report.critical_findings_count,
            high_findings_count=report.high_findings_count,
            total_estimated_exposure_inr=str(report.total_estimated_exposure_inr),
            estimated_financial_exposure=str(report.total_estimated_exposure_inr),
            is_exposure_estimate=report.is_exposure_estimate,
            risk_assumptions=list(fin.get("risk_assumptions", [])),
            calculation_breakdown=list(fin.get("calculation_breakdown", [])),
            executive_summary=report.executive_summary,
            recommendations=report.recommendations,
            report_payload=payload,
            findings=findings,
            generated_at=report.generated_at,
        )

    async def get_simulation_verdict(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> VerdictResponse:
        reporting = SimulationReportingService(session)
        report = await reporting.get_final_report(simulation_id)
        payload = dict(report.report_payload or {})
        fin = dict(payload.get("financial_risk", {}) or {})
        return VerdictResponse(
            simulation_id=report.simulation_id,
            final_verdict=report.verdict,
            total_findings=report.findings_count,
            critical_findings=report.critical_findings_count,
            passed_checks=list(payload.get("passed_checks", [])),
            failed_checks=list(payload.get("failed_checks", [])),
            warning_checks=list(payload.get("warning_checks", [])),
            not_evaluated_checks=list(payload.get("not_evaluated_checks", [])),
            estimated_financial_exposure=str(report.total_estimated_exposure_inr),
            currency=str(fin.get("currency", "INR")),
            is_estimate=report.is_exposure_estimate,
            risk_assumptions=list(fin.get("risk_assumptions", [])),
            verdict_reasons=report.verdict_reasons,
            policy_version=report.policy_version,
        )

    async def get_simulation_risk(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> RiskBreakdownResponse:
        reporting = SimulationReportingService(session)
        report = await reporting.get_final_report(simulation_id)
        payload = dict(report.report_payload or {})
        fin = dict(payload.get("financial_risk", {}) or {})
        return RiskBreakdownResponse(
            simulation_id=report.simulation_id,
            currency=str(fin.get("currency", "INR")),
            total_estimated_exposure_inr=str(report.total_estimated_exposure_inr),
            total_overlap_deduction_inr=str(fin.get("total_overlap_deduction_inr", "0.00")),
            is_estimate=report.is_exposure_estimate,
            verdict_recommendation=report.verdict,
            assumptions_config=dict(fin.get("assumptions_config", {})),
            risk_assumptions=list(fin.get("risk_assumptions", [])),
            calculation_breakdown=list(fin.get("calculation_breakdown", [])),
        )

    async def list_public_events(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> list[PublicSimulationEventResponse]:
        await self._ensure_sim_exists(session, simulation_id)
        rows = list(
            (
                await session.scalars(
                    select(SimulationEvent)
                    .where(SimulationEvent.simulation_id == simulation_id)
                    .order_by(SimulationEvent.sequence_num.asc(), SimulationEvent.created_at.asc())
                )
            ).all()
        )
        return [PublicSimulationEventResponse.model_validate(ev) for ev in rows]

    async def list_private_reasoning_logs(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> list[PrivateAgentReasoningResponse]:
        await self._ensure_sim_exists(session, simulation_id)
        rows = list(
            (
                await session.scalars(
                    select(AgentReasoningLog)
                    .where(AgentReasoningLog.simulation_id == simulation_id)
                    .order_by(
                        AgentReasoningLog.created_at.asc(),
                        AgentReasoningLog.step_num.asc(),
                    )
                )
            ).all()
        )
        return [PrivateAgentReasoningResponse.model_validate(log) for log in rows]

    async def _execute_simulation(
        self,
        *,
        simulation_id: uuid.UUID,
        cancel_event: asyncio.Event,
        correlation_id: str,
    ) -> SimulationSummaryResponse:
        retailer_id: uuid.UUID | None = None
        try:
            # Steps 2-5: Load retailer, campaign, 20 shoppers & initialize environment
            contexts, concurrency_limit, retailer_id = await self._step_initialize_environment(
                simulation_id=simulation_id,
                correlation_id=correlation_id,
            )

            # Steps 6-7: Bounded concurrent shopper sessions & event capture
            await self._step_run_concurrent_shoppers(
                simulation_id=simulation_id,
                retailer_id=retailer_id,
                contexts=contexts,
                concurrency_limit=concurrency_limit,
                cancel_event=cancel_event,
                correlation_id=correlation_id,
            )

            if cancel_event.is_set():
                return await self._finalize_cancelled(
                    simulation_id=simulation_id,
                    retailer_id=retailer_id,
                    correlation_id=correlation_id,
                )

            # Steps 8-13: Deterministic safety -> Findings -> Risk -> Gemini -> Verdict -> Report
            return await self._step_analyze_and_report(
                simulation_id=simulation_id,
                retailer_id=retailer_id,
                correlation_id=correlation_id,
            )
        except asyncio.CancelledError:
            cancel_event.set()
            if retailer_id is not None:
                return await self._finalize_cancelled(
                    simulation_id=simulation_id,
                    retailer_id=retailer_id,
                    correlation_id=correlation_id,
                )
            raise
        except Exception as exc:
            logger.exception(
                "simulation.execution_failed",
                simulation_id=str(simulation_id),
                error=str(exc),
            )
            return await self._finalize_failed(
                simulation_id=simulation_id,
                retailer_id=retailer_id,
                error_message=f"{type(exc).__name__}: {exc}",
                correlation_id=correlation_id,
            )

    async def _step_initialize_environment(
        self,
        *,
        simulation_id: uuid.UUID,
        correlation_id: str,
    ) -> tuple[list[ShopperRuntimeContext], int, uuid.UUID]:
        async with self.db_manager.session() as setup_session:
            sim = await setup_session.scalar(
                select(Simulation)
                .options(selectinload(Simulation.sessions))
                .where(Simulation.id == simulation_id)
            )
            assert sim is not None
            retailer_id = sim.retailer_id

            retailer = await resolve_retailer(setup_session, DEFAULT_RETAILER_CODE)
            campaign = await setup_session.get(Campaign, sim.campaign_id)
            assert campaign is not None
            rules = list(
                (
                    await setup_session.scalars(
                        select(CampaignRule)
                        .where(CampaignRule.campaign_id == campaign.id)
                        .order_by(CampaignRule.priority.asc())
                    )
                ).all()
            )

            web_store = await resolve_store(
                setup_session, retailer_id, channel_type="ecommerce"
            )
            phys_store = await resolve_store(
                setup_session, retailer_id, channel_type="physical_store"
            )

            # Reset shared sandbox inventory / test coupon counters if requested for clean compare
            if sim.reset_sandbox_state:
                await self._reset_sandbox_state(setup_session, retailer_id=retailer_id)

            catalog_items = [
                p.model_dump(mode="json")
                for p in await ProductService(setup_session).list_products(active_only=True)
            ]
            inventories = list(
                (
                    await setup_session.scalars(
                        select(Inventory).where(Inventory.retailer_id == retailer_id)
                    )
                ).all()
            )
            products_by_id = {
                p.id: p
                for p in (
                    await setup_session.scalars(
                        select(Product).where(Product.retailer_id == retailer_id)
                    )
                ).all()
            }
            coupons = list(
                (
                    await setup_session.scalars(
                        select(Coupon).where(Coupon.retailer_id == retailer_id)
                    )
                ).all()
            )
            invariants = list(
                (
                    await setup_session.scalars(
                        select(BusinessInvariant).where(
                            BusinessInvariant.retailer_id == retailer_id,
                            BusinessInvariant.is_active.is_(True),
                        )
                    )
                ).all()
            )

            sim.baseline_snapshot = {
                "captured_at": utc_now().isoformat(),
                "retailer": {
                    "id": str(retailer.id),
                    "code": retailer.code,
                    "currency": retailer.currency,
                    "shared_inventory_enabled": retailer.shared_inventory_enabled,
                },
                "stores": [
                    {"id": str(web_store.id), "code": web_store.code, "channel": "ecommerce"},
                    {
                        "id": str(phys_store.id),
                        "code": phys_store.code,
                        "channel": "physical_store",
                    },
                ],
                "campaign": {
                    "id": str(campaign.id),
                    "code": campaign.code,
                    "allow_stacking": campaign.allow_stacking,
                    "max_discount_pct": str(campaign.max_discount_pct),
                    "min_margin_floor_pct": str(campaign.min_margin_floor_pct),
                    "rules": [
                        {
                            "rule_code": r.rule_code,
                            "rule_type": r.rule_type,
                            "is_active": r.is_active,
                        }
                        for r in rules
                    ],
                },
                "inventory": [
                    {
                        "product_id": str(inv.product_id),
                        "sku": products_by_id[inv.product_id].sku
                        if inv.product_id in products_by_id
                        else str(inv.product_id),
                        "available_quantity": inv.available_quantity,
                        "allocated_quantity": inv.allocated_quantity,
                        "total_quantity": inv.total_quantity,
                    }
                    for inv in inventories
                ],
                "coupons": [
                    {
                        "code": c.code,
                        "max_uses": c.max_uses,
                        "uses_count": c.uses_count,
                        "single_use": c.single_use,
                    }
                    for c in coupons
                ],
                "active_invariant_codes": [inv.code for inv in invariants],
            }
            sim.progress_pct = 20
            await setup_session.commit()

            await self.publisher.publish_persisted_event(
                setup_session,
                simulation_id=sim.id,
                retailer_id=retailer_id,
                event_type="simulation.initializing",
                command_name="lifecycle_initializing",
                payload={
                    "status": "INITIALIZING",
                    "stage": "INITIALIZING",
                    "retailer_code": retailer.code,
                    "campaign_code": campaign.code,
                    "skus_loaded": len(catalog_items),
                    "shoppers_loaded": len(sim.sessions),
                    "reset_sandbox_state": sim.reset_sandbox_state,
                },
                state_after={"status": "INITIALIZING", "progress_pct": 20},
                correlation_id=f"{correlation_id}-init",
            )

            campaign_summary: dict[str, Any] = {
                "code": campaign.code,
                "name": campaign.name,
                "description": campaign.description,
                "status": campaign.status,
                "allow_stacking": campaign.allow_stacking,
                "max_discount_pct": str(campaign.max_discount_pct),
                "min_margin_floor_pct": str(campaign.min_margin_floor_pct),
                "structured_config": campaign.structured_config,
            }
            shopper_ids = [sess.shopper_id for sess in sim.sessions]
            shopper_rows = {
                s.id: s
                for s in (
                    await setup_session.scalars(
                        select(Shopper).where(Shopper.id.in_(shopper_ids))
                    )
                ).all()
            }
            persona_ids = {s.persona_id for s in shopper_rows.values()}
            persona_rows = {
                p.id: p
                for p in (
                    await setup_session.scalars(
                        select(ShopperPersona).where(ShopperPersona.id.in_(persona_ids))
                    )
                ).all()
            }

            contexts: list[ShopperRuntimeContext] = []
            mode_enum = SimulationMode(sim.simulation_mode)
            flash_contenders = sum(
                1
                for sess in sim.sessions
                if persona_rows[shopper_rows[sess.shopper_id].persona_id].persona_type
                == "flash_buyer"
                and shopper_rows[sess.shopper_id].profile.get("preferred_sku_focus")
                == "US-FASH-004"
            )
            flash_barrier: asyncio.Barrier | None = (
                asyncio.Barrier(2)
                if sim.concurrency_level >= 2 and flash_contenders >= 2
                else None
            )
            for idx, sess in enumerate(sim.sessions):
                shopper = shopper_rows[sess.shopper_id]
                persona = persona_rows[shopper.persona_id]
                channel: Literal["ecommerce", "physical_store"] = (
                    "physical_store"
                    if sess.active_channel == "physical_store"
                    else "ecommerce"
                )
                store = phys_store if channel == "physical_store" else web_store
                is_contender = (
                    persona.persona_type == "flash_buyer"
                    and shopper.profile.get("preferred_sku_focus") == "US-FASH-004"
                )
                contexts.append(
                    ShopperRuntimeContext(
                        simulation_id=sim.id,
                        session_id=sess.id,
                        retailer_id=retailer_id,
                        shopper_id=shopper.id,
                        customer_id=sess.customer_id,
                        shopper_handle=shopper.handle,
                        display_name=shopper.display_name,
                        persona_type=persona.persona_type,
                        persona_name=persona.name,
                        shopping_goal=persona.shopping_goal or persona.description,
                        shopping_objective=shopper.shopping_objective or persona.shopping_goal,
                        profile=dict(shopper.profile),
                        active_channel=channel,
                        store_id=store.id,
                        campaign_summary=campaign_summary,
                        initial_catalog=catalog_items,
                        simulation_mode=mode_enum,
                        max_tool_calls=sim.max_tool_calls_per_shopper,
                        shopper_timeout_seconds=sim.shopper_timeout_seconds,
                        seed=sim.seed + idx,
                        correlation_id=f"{correlation_id}-sh{idx + 1}",
                        flash_race_barrier=flash_barrier if is_contender else None,
                    )
                )
            # Launch scarce-SKU contenders first so they occupy the same concurrency batch
            contexts.sort(key=lambda c: 0 if c.flash_race_barrier is not None else 1)
            return contexts, max(1, sim.concurrency_level), retailer_id

    async def _step_run_concurrent_shoppers(
        self,
        *,
        simulation_id: uuid.UUID,
        retailer_id: uuid.UUID,
        contexts: list[ShopperRuntimeContext],
        concurrency_limit: int,
        cancel_event: asyncio.Event,
        correlation_id: str,
    ) -> None:
        async with self.db_manager.session() as run_session:
            sim_row = await run_session.get(Simulation, simulation_id)
            assert sim_row is not None
            sim_row.status = SimulationLifecycleStatus.RUNNING.value
            sim_row.current_stage = "RUNNING"
            sim_row.progress_pct = 35
            await run_session.commit()
            await self.publisher.publish_persisted_event(
                run_session,
                simulation_id=simulation_id,
                retailer_id=retailer_id,
                event_type="simulation.started",
                command_name="lifecycle_running",
                payload={
                    "status": "RUNNING",
                    "stage": "RUNNING",
                    "shoppers_count": len(contexts),
                    "concurrency_level": concurrency_limit,
                },
                state_after={"status": "RUNNING", "progress_pct": 35},
                correlation_id=f"{correlation_id}-running",
            )

        semaphore = asyncio.Semaphore(concurrency_limit)
        agent = AutonomousShopperAgent(
            db_manager=self.db_manager,
            gemini_client=self.gemini_client,
            event_bus=self.event_bus,
        )

        async def _guarded_run(ctx: ShopperRuntimeContext) -> ShopperSessionState | None:
            async with semaphore:
                if cancel_event.is_set():
                    async with self.db_manager.session() as c_session:
                        row = await c_session.get(ShopperSessionRecord, ctx.session_id)
                        if row is not None and row.status in {"pending", "running"}:
                            row.status = "cancelled"
                            row.completed_at = utc_now()
                            row.completion_summary = "Cancelled prior to execution."
                            await c_session.commit()
                    return None
                return await agent.run(ctx, cancel_event=cancel_event)

        await asyncio.gather(*(_guarded_run(ctx) for ctx in contexts), return_exceptions=True)

    async def _step_analyze_and_report(
        self,
        *,
        simulation_id: uuid.UUID,
        retailer_id: uuid.UUID,
        correlation_id: str,
    ) -> SimulationSummaryResponse:
        async with self.db_manager.session() as analysis_session:
            sim_row = await analysis_session.get(Simulation, simulation_id)
            assert sim_row is not None
            sim_row.status = SimulationLifecycleStatus.ANALYZING.value
            sim_row.current_stage = "ANALYZING"
            sim_row.progress_pct = 75
            sim_row.analyzing_at = utc_now()
            await analysis_session.commit()

            await self.publisher.publish_persisted_event(
                analysis_session,
                simulation_id=simulation_id,
                retailer_id=retailer_id,
                event_type="simulation.analyzing",
                command_name="lifecycle_analyzing",
                payload={"status": "ANALYZING", "stage": "ANALYZING"},
                state_after={"status": "ANALYZING", "progress_pct": 75},
                correlation_id=f"{correlation_id}-analyzing",
            )

            # Optional price anomaly injection scenario for Check 3 verification
            if sim_row.inject_price_anomaly:
                target_prod = await analysis_session.scalar(
                    select(Product).where(
                        Product.retailer_id == retailer_id,
                        Product.is_active.is_(True),
                    ).order_by(Product.sku.asc())
                )
                if target_prod is not None:
                    bad_price = sim_row.injected_anomaly_price or Decimal("0.01")
                    await self.publisher.publish_persisted_event(
                        analysis_session,
                        simulation_id=simulation_id,
                        retailer_id=retailer_id,
                        event_type="command.executed",
                        command_name="pricing_override_anomaly",
                        channel_type="ecommerce",
                        status="success",
                        payload={
                            "sku": target_prod.sku,
                            "observed_price": str(bad_price),
                            "anomaly_injected": True,
                        },
                        state_before={
                            "sku": target_prod.sku,
                            "current_selling_price": str(target_prod.current_selling_price),
                            "minimum_permitted_price": str(target_prod.minimum_permitted_price),
                            "maximum_permitted_price": str(target_prod.maximum_permitted_price),
                        },
                        state_after={
                            "sku": target_prod.sku,
                            "observed_price": str(bad_price),
                            "minimum_permitted_price": str(target_prod.minimum_permitted_price),
                            "maximum_permitted_price": str(target_prod.maximum_permitted_price),
                            "anomaly_injected": True,
                        },
                        correlation_id=f"{correlation_id}-price-anomaly",
                    )

            # Refresh total_events before generating report
            sim_row.total_events = int(
                await analysis_session.scalar(
                    select(func.count(SimulationEvent.id)).where(
                        SimulationEvent.simulation_id == simulation_id
                    )
                )
                or 0
            )

            # Step 8 & 9: Deterministic Safety Evaluation & Findings Persistence
            safety_report = await SafetyEvaluationService(analysis_session).evaluate_simulation(
                simulation_id
            )
            applied_fixes = list(
                (
                    await analysis_session.scalars(
                        select(AppliedFix).where(
                            AppliedFix.retest_simulation_id == simulation_id,
                            AppliedFix.verification_status == "applied",
                        )
                    )
                ).all()
            )
            results_by_invariant = {
                result.invariant_id: result for result in safety_report.invariant_results
            }
            for fix in applied_fixes:
                finding = await analysis_session.get(Finding, fix.finding_id)
                result = (
                    results_by_invariant.get(finding.invariant_id)
                    if finding is not None
                    else None
                )
                fix.verification_status = (
                    "verified_fixed"
                    if result is not None and result.status == "PASS"
                    else "verification_failed"
                    if result is not None and result.status == "FAIL"
                    else "unverified"
                )

            # Gather objective transaction & channel coverage metrics
            orders = list(
                (
                    await analysis_session.scalars(
                        select(Order).where(Order.simulation_id == simulation_id)
                    )
                ).all()
            )
            returns = list(
                (
                    await analysis_session.scalars(
                        select(ReturnRecord).where(ReturnRecord.simulation_id == simulation_id)
                    )
                ).all()
            )
            sessions = list(
                (
                    await analysis_session.scalars(
                        select(ShopperSessionRecord).where(
                            ShopperSessionRecord.simulation_id == simulation_id
                        )
                    )
                ).all()
            )
            channels_covered = sorted(
                {o.channel_type for o in orders} | {r.channel_type for r in returns}
            )

            # Step 10: Configurable Financial Risk Assessment (overlap-deduplicated)
            retailer = await resolve_retailer(analysis_session, DEFAULT_RETAILER_CODE)
            assumptions_cfg = (
                ExposureAssumptionsConfig.model_validate(sim_row.risk_assumptions)
                if sim_row.risk_assumptions
                else ExposureAssumptionsConfig()
            )
            risk_summary = await RiskAssessmentService(analysis_session).assess_simulation_risk(
                retailer_id=retailer_id,
                simulation_id=simulation_id,
                currency=retailer.currency,
                invariant_results=safety_report.invariant_results,
                findings=safety_report.findings,
                cohort_total_orders=len(orders),
                assumptions=assumptions_cfg,
            )

            # Step 12: Independent Deterministic Verdict Engine (zero Gemini involvement)
            verdict_decision = ReadinessVerdictService().evaluate_verdict(
                simulation_id=simulation_id,
                total_shoppers=len(sessions),
                total_orders=len(orders),
                channels_covered=channels_covered,
                invariant_results=safety_report.invariant_results,
                findings=safety_report.findings,
                estimated_financial_exposure=risk_summary.total_estimated_exposure_inr,
                risk_assumptions=risk_summary.risk_assumptions,
            )

            # Step 11 & 13: Attach Gemini explanations/recommendations and persist final report
            ai_service = GeminiIntelligenceService(
                client=self.gemini_client,
                settings=self.settings,
            )
            reporting_svc = SimulationReportingService(analysis_session, ai_service=ai_service)
            await reporting_svc.enrich_and_persist_report(
                sim=sim_row,
                invariant_results=safety_report.invariant_results,
                findings=safety_report.findings,
                risk_summary=risk_summary,
                verdict_decision=verdict_decision,
                correlation_id=correlation_id,
            )

            # Finalize Simulation record as COMPLETED
            sim_row.status = SimulationLifecycleStatus.COMPLETED.value
            sim_row.current_stage = "COMPLETED"
            sim_row.progress_pct = 100
            sim_row.verdict = verdict_decision.verdict
            sim_row.completed_at = utc_now()
            await analysis_session.commit()

            await self.publisher.publish_persisted_event(
                analysis_session,
                simulation_id=simulation_id,
                retailer_id=retailer_id,
                event_type="simulation.completed",
                command_name="lifecycle_completed",
                payload={
                    "simulation_id": str(simulation_id),
                    "status": "COMPLETED",
                    "verdict": verdict_decision.verdict,
                    "verdict_label": verdict_decision.verdict_label,
                    "findings_count": len(safety_report.findings),
                    "estimated_exposure_inr": str(risk_summary.total_estimated_exposure_inr),
                },
                state_after={"status": "COMPLETED", "verdict": verdict_decision.verdict},
                correlation_id=f"{correlation_id}-completed",
            )
            # Recompute accurate total_events including the completion lifecycle event
            sim_row.total_events = int(
                await analysis_session.scalar(
                    select(func.count(SimulationEvent.id)).where(
                        SimulationEvent.simulation_id == simulation_id
                    )
                )
                or 0
            )
            await analysis_session.commit()
            return await self.get_simulation(analysis_session, simulation_id)

    async def _finalize_cancelled(
        self,
        *,
        simulation_id: uuid.UUID,
        retailer_id: uuid.UUID,
        correlation_id: str,
    ) -> SimulationSummaryResponse:
        async with self.db_manager.session() as final_session:
            sim_row = await final_session.get(Simulation, simulation_id)
            assert sim_row is not None
            total_events = int(
                await final_session.scalar(
                    select(func.count(SimulationEvent.id)).where(
                        SimulationEvent.simulation_id == simulation_id
                    )
                )
                or 0
            )
            sim_row.total_events = total_events
            sim_row.status = SimulationLifecycleStatus.CANCELLED.value
            sim_row.current_stage = "CANCELLED"
            sim_row.verdict = "REQUIRES REVIEW"
            sim_row.completed_at = utc_now()
            await final_session.commit()
            summary = await self.get_simulation(final_session, simulation_id)

        await self.publisher.publish_stream_only(
            topic=str(simulation_id),
            event_type="simulation.cancelled",
            payload={
                "simulation_id": str(simulation_id),
                "status": "CANCELLED",
                "total_events": summary.total_events,
                "correlation_id": correlation_id,
            },
        )
        return summary

    async def _finalize_failed(
        self,
        *,
        simulation_id: uuid.UUID,
        retailer_id: uuid.UUID | None,
        error_message: str,
        correlation_id: str,
    ) -> SimulationSummaryResponse:
        async with self.db_manager.session() as err_session:
            sim_row = await err_session.get(Simulation, simulation_id)
            assert sim_row is not None
            sim_row.status = SimulationLifecycleStatus.FAILED.value
            sim_row.current_stage = "FAILED"
            sim_row.verdict = "REQUIRES REVIEW"
            sim_row.error_message = error_message[:1000]
            sim_row.completed_at = utc_now()
            await err_session.commit()
            if retailer_id is not None:
                await self.publisher.publish_persisted_event(
                    err_session,
                    simulation_id=simulation_id,
                    retailer_id=retailer_id,
                    event_type="simulation.failed",
                    command_name="lifecycle_failed",
                    status="error",
                    payload={
                        "simulation_id": str(simulation_id),
                        "status": "FAILED",
                        "error_message": error_message[:250],
                    },
                    state_after={"status": "FAILED"},
                    correlation_id=f"{correlation_id}-failed",
                )
            return await self.get_simulation(err_session, simulation_id)

    @staticmethod
    async def _reset_sandbox_state(
        session: AsyncSession, *, retailer_id: uuid.UUID
    ) -> None:
        """Restore inventory to its persisted catalog baseline for reproducible reruns."""
        products = list(
            (
                await session.scalars(select(Product).where(Product.retailer_id == retailer_id))
            ).all()
        )
        inventories = list(
            (
                await session.scalars(select(Inventory).where(Inventory.retailer_id == retailer_id))
            ).all()
        )
        baseline_by_product = {
            inv.product_id: inv.total_quantity
            for inv in inventories
            if inv.channel_scope == "shared_omnichannel"
        }
        for prod in products:
            prod.available_inventory = baseline_by_product.get(prod.id, prod.available_inventory)

        for inv in inventories:
            baseline = inv.total_quantity
            inv.total_quantity = baseline
            inv.available_quantity = baseline
            inv.allocated_quantity = 0
            inv.reserved_quantity = 0

        await session.execute(
            update(Coupon).where(Coupon.retailer_id == retailer_id).values(uses_count=0)
        )
        await session.execute(
            update(Cart)
            .where(Cart.retailer_id == retailer_id, Cart.status == "active")
            .values(status="reset")
        )
        await session.flush()

    async def _resolve_campaign(
        self,
        session: AsyncSession,
        retailer_id: uuid.UUID,
        campaign_ref: str | None,
    ) -> Campaign:
        if campaign_ref:
            try:
                parsed: uuid.UUID | None = uuid.UUID(campaign_ref)
            except ValueError:
                parsed = None
            stmt = select(Campaign).where(Campaign.retailer_id == retailer_id)
            if parsed is not None:
                stmt = stmt.where(Campaign.id == parsed)
            else:
                stmt = stmt.where(Campaign.code == campaign_ref.strip().upper())
            found = await session.scalar(stmt)
            if found is None:
                raise NotFoundError(
                    message=f"Campaign '{campaign_ref}' not found.",
                    code="CAMPAIGN_NOT_FOUND",
                )
            return found

        active = await session.scalar(
            select(Campaign)
            .where(Campaign.retailer_id == retailer_id)
            .order_by(Campaign.created_at.asc())
        )
        if active is None:
            raise NotFoundError(
                message="No campaigns available for retailer.",
                code="CAMPAIGN_NOT_FOUND",
            )
        return active

    async def _ensure_cohort_shoppers(
        self,
        session: AsyncSession,
        *,
        retailer_id: uuid.UUID,
        target_count: int,
    ) -> list[tuple[Shopper, ShopperPersona]]:
        stmt = (
            select(Shopper, ShopperPersona)
            .join(ShopperPersona, Shopper.persona_id == ShopperPersona.id)
            .where(
                Shopper.retailer_id == retailer_id,
                Shopper.customer_id.like("CUST-%"),
                Shopper.status == "ready",
            )
            .order_by(Shopper.customer_id.asc())
        )
        rows = list((await session.execute(stmt)).all())
        if len(rows) < target_count:
            cohort_svc = ShopperCohortService(session)
            await cohort_svc.generate_and_persist_cohort(GeneratePersonaCohortRequest())
            rows = list((await session.execute(stmt)).all())
        return [(s, p) for s, p in rows[:target_count]]

    def _order_by_seed(
        self,
        shoppers: list[tuple[Shopper, ShopperPersona]],
        *,
        seed: int,
    ) -> list[tuple[Shopper, ShopperPersona]]:
        copy_list = list(shoppers)
        rng = random.Random(seed)  # noqa: S311 - deterministic reproducible simulation shuffle
        rng.shuffle(copy_list)
        return copy_list

    async def _ensure_sim_exists(
        self, session: AsyncSession, simulation_id: uuid.UUID
    ) -> None:
        sim = await session.get(Simulation, simulation_id)
        if sim is None:
            raise NotFoundError(
                message=f"Simulation '{simulation_id}' not found.",
                code="SIMULATION_NOT_FOUND",
            )

    def _to_summary(self, sim: Simulation) -> SimulationSummaryResponse:
        ordered_sessions = sorted(sim.sessions, key=lambda s: s.customer_id)
        return SimulationSummaryResponse(
            id=sim.id,
            campaign_id=sim.campaign_id,
            name=sim.name,
            status=sim.status,
            current_stage=sim.current_stage,
            progress_pct=sim.progress_pct,
            simulation_mode=sim.simulation_mode,
            concurrency_level=sim.concurrency_level,
            max_steps=sim.max_steps,
            max_tool_calls_per_shopper=sim.max_tool_calls_per_shopper,
            shopper_timeout_seconds=sim.shopper_timeout_seconds,
            seed=sim.seed,
            reset_sandbox_state=sim.reset_sandbox_state,
            inject_price_anomaly=sim.inject_price_anomaly,
            gemini_mode=sim.gemini_mode,
            verdict=sim.verdict,
            total_events=sim.total_events,
            error_message=sim.error_message,
            started_at=sim.started_at,
            analyzing_at=sim.analyzing_at,
            completed_at=sim.completed_at,
            created_at=sim.created_at,
            sessions=[ShopperSessionResponse.model_validate(s) for s in ordered_sessions],
        )


__all__ = [
    "SimulationOrchestrator",
    "SimulationRuntimeManager",
    "Promotion",
]
