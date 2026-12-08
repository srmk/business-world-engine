"""Tests for central simulation orchestration, lifecycle, safety, risk, verdict & APIs."""

import uuid
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from backend.app.core.config import Settings
from backend.app.domains.safety.models import BusinessInvariant
from backend.app.domains.safety.service import InvariantEvaluationResult
from backend.app.domains.simulation.modes import SimulationLifecycleStatus, SimulationMode
from backend.app.domains.simulation.runtime import SimulationOrchestrator, SimulationRuntimeManager
from backend.app.domains.simulation.schemas import CreateSimulationRequest
from backend.app.domains.verdict.service import ReadinessVerdictService
from backend.app.events.bus import AsyncEventBus, StreamEvent
from backend.app.events.publisher import ReliableEventPublisher
from backend.app.main import create_app


@pytest.mark.asyncio
async def test_vulnerable_vs_fixed_campaign_lifecycle_and_all_apis(tmp_path: Path) -> None:
    db_file = tmp_path / "orchestrator_e2e.db"
    app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
            gemini_mode="deterministic_fallback",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # 1. Create simulation in CREATED state
            create_res = await client.post(
                "/api/simulations",
                json={
                    "simulation_mode": "VULNERABLE",
                    "concurrency_level": 5,
                    "max_tool_calls_per_shopper": 8,
                    "shopper_timeout_seconds": 30.0,
                    "seed": 1234,
                    "shopper_count": 20,
                    "reset_sandbox_state": True,
                },
            )
            assert create_res.status_code == 201
            created = create_res.json()["data"]
            sim_vuln_id = created["id"]
            assert created["status"] == SimulationLifecycleStatus.CREATED.value
            assert created["current_stage"] == "CREATED"
            assert created["progress_pct"] == 5

            # 2. Run VULNERABLE simulation end-to-end
            run_res = await client.post(
                f"/api/simulations/{sim_vuln_id}/run",
                json={"execute_in_background": False},
            )
            assert run_res.status_code == 200
            finished_vuln = run_res.json()["data"]
            assert finished_vuln["status"] == "COMPLETED"
            assert finished_vuln["current_stage"] == "COMPLETED"
            assert finished_vuln["progress_pct"] == 100
            assert finished_vuln["verdict"] == "LAUNCH BLOCKED"

            # 3. Verify Status, Shoppers, Events, Findings, and Final Results APIs
            status_res = await client.get(f"/api/simulations/{sim_vuln_id}/status")
            assert status_res.status_code == 200
            status_data = status_res.json()["data"]
            assert status_data["status"] == "COMPLETED"
            assert status_data["verdict"] == "LAUNCH BLOCKED"
            assert status_data["campaign_id"] == finished_vuln["campaign_id"]
            assert status_data["campaign_name"]
            assert sum(status_data["shopper_status_counts"].values()) == 20

            shoppers_res = await client.get(f"/api/simulations/{sim_vuln_id}/shoppers")
            assert shoppers_res.status_code == 200
            shoppers_data = shoppers_res.json()["data"]
            assert len(shoppers_data) == 20
            assert all(s["tool_calls_count"] >= 1 for s in shoppers_data)

            events_res = await client.get(f"/api/simulations/{sim_vuln_id}/events")
            assert events_res.status_code == 200
            events_data = events_res.json()["data"]
            lifecycle_cmds = [
                ev["command_name"] for ev in events_data if ev["channel_type"] == "system"
            ]
            assert lifecycle_cmds == [
                "lifecycle_created",
                "lifecycle_initializing",
                "lifecycle_running",
                "lifecycle_analyzing",
                "lifecycle_completed",
            ]

            findings_res = await client.get(f"/api/simulations/{sim_vuln_id}/findings")
            assert findings_res.status_code == 200
            vuln_findings = findings_res.json()["data"]
            assert len(vuln_findings) >= 2
            failed_codes = {f["invariant_code"] for f in vuln_findings}
            assert {
                "INV_MARGIN_FLOOR",
                "INV_LOYALTY_REVERSAL_CONSISTENT",
            }.intersection(failed_codes)
            assert all(f["ai_explanation"] is not None for f in vuln_findings)
            assert all("root_cause" in f["ai_explanation"] for f in vuln_findings)

            results_res = await client.get(f"/api/simulations/{sim_vuln_id}/results")
            assert results_res.status_code == 200
            vuln_results = results_res.json()["data"]
            assert vuln_results["verdict"] == "LAUNCH BLOCKED"
            assert vuln_results["verdict_label"] == "LAUNCH BLOCKED"
            assert vuln_results["is_exposure_estimate"] is True
            assert Decimal(vuln_results["total_estimated_exposure_inr"]) > Decimal("0.00")
            assert "executive_summary" in vuln_results
            assert vuln_results["recommendations"]

            # Verify SSE replay stream delivers terminal simulation.completed event cleanly
            async with client.stream(
                "GET", f"/api/simulations/{sim_vuln_id}/stream?since_sequence=0"
            ) as stream_res:
                assert stream_res.status_code == 200
                body_text = (await stream_res.aread()).decode("utf-8")
                assert "simulation.created" in body_text
                assert "simulation.completed" in body_text
                assert '"record":' in body_text

            # 4. Run the SAME campaign in FIXED mode using /api/simulations/start
            fixed_start = await client.post(
                "/api/simulations/start",
                json={
                    "simulation_mode": "FIXED",
                    "concurrency_level": 5,
                    "max_tool_calls_per_shopper": 8,
                    "shopper_timeout_seconds": 30.0,
                    "seed": 1234,
                    "shopper_count": 20,
                    "reset_sandbox_state": True,
                    "execute_in_background": False,
                },
            )
            assert fixed_start.status_code == 201
            finished_fixed = fixed_start.json()["data"]
            sim_fixed_id = finished_fixed["id"]
            assert sim_fixed_id != sim_vuln_id
            assert finished_fixed["status"] == "COMPLETED"
            assert finished_fixed["verdict"] == "READY"

            fixed_findings = (await client.get(f"/api/simulations/{sim_fixed_id}/findings")).json()[
                "data"
            ]
            assert fixed_findings == []

            fixed_results = (await client.get(f"/api/simulations/{sim_fixed_id}/results")).json()[
                "data"
            ]
            assert fixed_results["verdict"] == "READY"
            assert fixed_results["verdict_label"] == "READY"
            assert Decimal(fixed_results["total_estimated_exposure_inr"]) == Decimal("0.00")
            assert len(fixed_results["invariant_results"]) == 4
            assert all(
                r["status"] == "PASS" for r in fixed_results["invariant_results"]
            )


@pytest.mark.asyncio
async def test_reproducible_seeded_scenarios(tmp_path: Path) -> None:
    db_file = tmp_path / "seeded_repro.db"
    app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
            gemini_mode="deterministic_fallback",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            payload = {
                "simulation_mode": "VULNERABLE",
                "concurrency_level": 1,
                "max_tool_calls_per_shopper": 8,
                "shopper_timeout_seconds": 30.0,
                "seed": 7777,
                "shopper_count": 8,
                "reset_sandbox_state": True,
                "execute_in_background": False,
            }
            r1 = (await client.post("/api/simulations/start", json=payload)).json()["data"]
            r2 = (await client.post("/api/simulations/start", json=payload)).json()["data"]

            res1 = (await client.get(f"/api/simulations/{r1['id']}/results")).json()["data"]
            res2 = (await client.get(f"/api/simulations/{r2['id']}/results")).json()["data"]

            assert [s["customer_id"] for s in r1["sessions"]] == [
                s["customer_id"] for s in r2["sessions"]
            ]
            assert res1["verdict"] == res2["verdict"]
            assert res1["findings_count"] == res2["findings_count"]
            assert res1["total_estimated_exposure_inr"] == res2["total_estimated_exposure_inr"]


@pytest.mark.asyncio
async def test_failed_lifecycle_and_reliable_publisher_resilience(tmp_path: Path) -> None:
    db_file = tmp_path / "failed_lifecycle.db"
    app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
            gemini_mode="deterministic_fallback",
        )
    )
    async with app.router.lifespan_context(app):
        db_manager = app.state.db_manager
        bus = app.state.event_bus
        rt_mgr = SimulationRuntimeManager()
        orch = SimulationOrchestrator(
            db_manager=db_manager,
            settings=app.state.settings,
            event_bus=bus,
            runtime_manager=rt_mgr,
        )

        # Create a simulation, then inject an execution failure cleanly
        async with db_manager.session() as session:
            created = await orch.create_simulation(
                session,
                CreateSimulationRequest(
                    simulation_mode=SimulationMode.FIXED,
                    shopper_count=2,
                    concurrency_level=1,
                ),
            )
            inv_count = len(
                (await session.scalars(select(BusinessInvariant))).all()
            )
            assert inv_count >= 7

        async def _boom(**_kwargs: object) -> None:
            raise RuntimeError("Simulated infrastructure outage in twin step")

        orch._step_run_concurrent_shoppers = _boom  # type: ignore[method-assign]
        failed_summary = await orch.start_simulation(created.id, execute_in_background=False)
        assert failed_summary.status == "FAILED"
        assert failed_summary.current_stage == "FAILED"
        assert failed_summary.verdict == "REQUIRES REVIEW"
        assert "Simulated infrastructure outage" in (failed_summary.error_message or "")

        # Verify publisher isolates stream failures
        class _BrokenBus(AsyncEventBus):
            async def publish(self, event: StreamEvent) -> int:
                raise RuntimeError("WebSocket pipe disconnected")

        publisher = ReliableEventPublisher(_BrokenBus())
        delivered = await publisher.publish_stream_only(
            topic="t1", event_type="simulation.ping", payload={"ok": True}
        )
        assert delivered == 0


def test_deterministic_readiness_verdict_rules() -> None:
    verdict_svc = ReadinessVerdictService()
    sim_id = uuid.uuid4()
    inv_id = uuid.uuid4()

    pass_res = InvariantEvaluationResult(
        invariant_id=inv_id,
        check_code="CHECK_1_MINIMUM_PROFIT_MARGIN",
        invariant_code="INV_MARGIN_FLOOR",
        name="Margin",
        category="pricing",
        status="PASS",
        severity="INFO",
        expected_behavior=">= 15%",
        actual_behavior="25%",
    )
    # 1. Zero orders -> INCONCLUSIVE (even if invariants did not fail)
    dec_empty = verdict_svc.evaluate_verdict(
        simulation_id=sim_id,
        total_shoppers=20,
        total_orders=0,
        channels_covered=[],
        invariant_results=[pass_res],
        findings=[],
    )
    assert dec_empty.verdict == "REQUIRES REVIEW"

    # 2. Single-channel for >= 4 shoppers -> REQUIRES REVIEW
    dec_single_ch = verdict_svc.evaluate_verdict(
        simulation_id=sim_id,
        total_shoppers=20,
        total_orders=5,
        channels_covered=["ecommerce"],
        invariant_results=[pass_res],
        findings=[],
    )
    assert dec_single_ch.verdict == "REQUIRES REVIEW"

    # 3. Omnichannel PASS -> READY when all 4 mandatory checks pass
    all_4_pass = [
        pass_res,
        InvariantEvaluationResult(
            invariant_id=inv_id,
            check_code="CHECK_2_INVENTORY_CONSISTENCY",
            invariant_code="INV_SINGLE_UNIT_NO_OVERSELL",
            name="Inventory",
            category="inventory",
            status="PASS",
            severity="INFO",
            expected_behavior=">= 0",
            actual_behavior="ok",
        ),
        InvariantEvaluationResult(
            invariant_id=inv_id,
            check_code="CHECK_3_PRICE_RANGE_VALIDATION",
            invariant_code="INV_PRICE_FLOOR",
            name="Price",
            category="pricing",
            status="PASS",
            severity="INFO",
            expected_behavior="in range",
            actual_behavior="ok",
        ),
        InvariantEvaluationResult(
            invariant_id=inv_id,
            check_code="CHECK_4_LOYALTY_POINTS_REVERSAL",
            invariant_code="INV_LOYALTY_REVERSAL_CONSISTENT",
            name="Loyalty",
            category="loyalty",
            status="PASS",
            severity="INFO",
            expected_behavior="reversed",
            actual_behavior="ok",
        ),
    ]
    dec_ready = verdict_svc.evaluate_verdict(
        simulation_id=sim_id,
        total_shoppers=20,
        total_orders=10,
        channels_covered=["ecommerce", "physical_store"],
        invariant_results=all_4_pass,
        findings=[],
    )
    assert dec_ready.verdict == "READY"
