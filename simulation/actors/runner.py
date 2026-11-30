"""Deterministic, barrier-synchronized Python virtual actor runner (no per-actor LLMs)."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from ai.schemas.scenario import ActorJourneyPlan, ScenarioPayload
from simulation.commands.schemas import CommandExecutionResult, CommandRequest
from simulation.digital_twin.manager import DigitalTwinManager
from simulation.transactions.engine import TransactionEngine


@dataclass(frozen=True)
class ActorRunSummary:
    """Execution summary for one virtual actor inside a scenario run."""

    actor_key: str
    channel_type: str
    step_results: list[CommandExecutionResult] = field(default_factory=list)


@dataclass(frozen=True)
class ScenarioExecutionSummary:
    """Deterministic summary of a scenario execution inside a Digital Twin."""

    run_id: uuid.UUID
    twin_id: uuid.UUID
    scenario_name: str
    concurrent_mode: bool
    actor_summaries: list[ActorRunSummary]
    total_commands: int
    succeeded_commands: int
    rejected_commands: int
    replayed_commands: int
    final_state_hash: str
    cancelled: bool = False


class VirtualActorRunner:
    """Executes ScenarioPayload actor journeys against an isolated Digital Twin."""

    def __init__(self, engine: TransactionEngine) -> None:
        self._engine = engine
        self._manager = DigitalTwinManager()

    def execute_scenario(
        self,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
        scenario: ScenarioPayload,
        scenario_id: uuid.UUID | None = None,
        run_id: uuid.UUID | None = None,
        seed: int | None = None,
        cancel_event: threading.Event | None = None,
    ) -> ScenarioExecutionSummary:
        """Run all actor journeys deterministically, using real threads for concurrent groups."""
        del seed  # Seed recorded for run reproducibility; step order is deterministic.
        effective_run_id = run_id or uuid.uuid4()

        # Partition actors into concurrent groups (explicit concurrency_group or global concurrent)
        groups: dict[str, list[ActorJourneyPlan]] = {}
        sequential: list[ActorJourneyPlan] = []
        for actor in scenario.actor_journeys:
            if actor.concurrency_group:
                groups.setdefault(actor.concurrency_group, []).append(actor)
            elif scenario.limits.concurrent_execution and len(scenario.actor_journeys) > 1:
                groups.setdefault("__concurrent__", []).append(actor)
            else:
                sequential.append(actor)

        actor_results: dict[str, ActorRunSummary] = {}

        # Run concurrent actor groups with barrier synchronization on threads
        for _group_name, members in groups.items():
            if len(members) == 1:
                res = self._run_single_actor(
                    tenant_id=tenant_id,
                    twin_id=twin_id,
                    actor=members[0],
                    scenario_id=scenario_id,
                    run_id=effective_run_id,
                    start_barrier=None,
                    commit_barrier=None,
                    cancel_event=cancel_event,
                )
                actor_results[members[0].actor_key] = res
                continue

            start_barrier = threading.Barrier(len(members), timeout=10.0)
            all_have_checkout = all(
                any(s.command == "checkout" for s in m.steps) for m in members
            )
            commit_barrier = (
                threading.Barrier(len(members), timeout=10.0) if all_have_checkout else None
            )

            with ThreadPoolExecutor(max_workers=len(members)) as pool:
                futures = [
                    pool.submit(
                        self._run_single_actor,
                        tenant_id=tenant_id,
                        twin_id=twin_id,
                        actor=member,
                        scenario_id=scenario_id,
                        run_id=effective_run_id,
                        start_barrier=start_barrier,
                        commit_barrier=commit_barrier,
                        cancel_event=cancel_event,
                    )
                    for member in members
                ]
                for member, fut in zip(members, futures, strict=True):
                    actor_results[member.actor_key] = fut.result()

        # Run remaining sequential actors in deterministic order
        for actor in sequential:
            actor_results[actor.actor_key] = self._run_single_actor(
                tenant_id=tenant_id,
                twin_id=twin_id,
                actor=actor,
                scenario_id=scenario_id,
                run_id=effective_run_id,
                start_barrier=None,
                commit_barrier=None,
                cancel_event=cancel_event,
            )

        ordered_summaries = [actor_results[a.actor_key] for a in scenario.actor_journeys]
        all_steps = [r for summary in ordered_summaries for r in summary.step_results]

        # Compute deterministic final state hash using a fresh session from engine factory
        if self._engine.session_factory is None:
            raise RuntimeError(
                "VirtualActorRunner requires TransactionEngine with session_factory."
            )
        db = self._engine.session_factory()
        try:
            final_hash = self._manager.compute_state_hash(
                db, tenant_id=tenant_id, twin_id=twin_id
            )
        finally:
            db.close()

        return ScenarioExecutionSummary(
            run_id=effective_run_id,
            twin_id=twin_id,
            scenario_name=scenario.name,
            concurrent_mode=bool(groups),
            actor_summaries=ordered_summaries,
            total_commands=len(all_steps),
            succeeded_commands=sum(1 for r in all_steps if r.result_status == "success"),
            rejected_commands=sum(1 for r in all_steps if r.result_status == "rejected"),
            replayed_commands=sum(
                1 for r in all_steps if r.result_status == "idempotent_replay"
            ),
            final_state_hash=final_hash,
            cancelled=bool(cancel_event and cancel_event.is_set()),
        )

    def _run_single_actor(
        self,
        *,
        tenant_id: uuid.UUID,
        twin_id: uuid.UUID,
        actor: ActorJourneyPlan,
        scenario_id: uuid.UUID | None,
        run_id: uuid.UUID,
        start_barrier: threading.Barrier | None,
        commit_barrier: threading.Barrier | None,
        cancel_event: threading.Event | None,
    ) -> ActorRunSummary:
        if start_barrier is not None:
            start_barrier.wait()

        results: list[CommandExecutionResult] = []
        checkout_synced = False
        ordered_steps = sorted(actor.steps, key=lambda s: s.step_order)
        prev_trace_id: str | None = None

        for step in ordered_steps:
            if cancel_event is not None and cancel_event.is_set():
                break
            if commit_barrier is not None and not checkout_synced and step.command == "checkout":
                commit_barrier.wait()
                checkout_synced = True

            params: dict[str, Any] = {
                k: (str(v) if not isinstance(v, (str, int, bool)) else v)
                for k, v in step.parameters.items()
            }
            req = CommandRequest(
                command_name=step.command,
                actor_key=actor.actor_key,
                channel_type=step.channel_type,
                location_code=step.location_code,
                parameters=params,
                idempotency_key=step.idempotency_key,
                run_id=run_id,
                scenario_id=scenario_id,
                causation_id=prev_trace_id,
            )
            res = self._engine.execute(tenant_id=tenant_id, twin_id=twin_id, request=req)
            prev_trace_id = str(res.trace_id)
            results.append(res)

        return ActorRunSummary(
            actor_key=actor.actor_key,
            channel_type=actor.channel_type,
            step_results=results,
        )
