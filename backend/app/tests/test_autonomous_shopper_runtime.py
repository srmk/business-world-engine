"""Tests for the 20-shopper Gemini autonomous runtime, 10 tools, concurrency, & cancel."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import func, select

from backend.app.ai.agents.shopper_runtime_agent import (
    AutonomousShopperAgent,
    ShopperRuntimeContext,
)
from backend.app.ai.gemini.client import GeminiClient
from backend.app.ai.gemini.config import GeminiConfig
from backend.app.ai.gemini.telemetry import AIUsageTracker
from backend.app.ai.tools.runtime_tools import (
    RUNTIME_TOOL_NAMES,
    validate_runtime_tool_call,
)
from backend.app.core.config import Settings
from backend.app.core.exceptions import AIServiceError
from backend.app.database.init_db import init_database
from backend.app.database.seed import seed_urbanstyle_data
from backend.app.database.session import DatabaseManager
from backend.app.domains.agents.service import GeneratePersonaCohortRequest, ShopperCohortService
from backend.app.domains.orders.models import Order
from backend.app.domains.retailers.lookup import resolve_retailer, resolve_store
from backend.app.domains.simulation.models import (
    AgentReasoningLog,
    ShopperSessionRecord,
    Simulation,
    SimulationEvent,
)
from backend.app.domains.simulation.modes import SimulationMode
from backend.app.domains.simulation.runtime import SimulationOrchestrator, SimulationRuntimeManager
from backend.app.domains.simulation.schemas import CreateSimulationRequest
from backend.app.events.bus import AsyncEventBus
from backend.app.main import create_app


class _ScriptedMockGeminiSDK:
    """Mock official SDK returning multi-turn function calls and inspecting fed tool results."""

    def __init__(self, responses: list[SimpleNamespace], *, delay_per_call: float = 0.0) -> None:
        self._responses = list(responses)
        self._delay = delay_per_call
        self.recorded_contents: list[Any] = []
        self.aio = SimpleNamespace(models=self)

    async def generate_content(self, **kwargs: Any) -> Any:
        if self._delay > 0:
            await asyncio.sleep(self._delay)
        self.recorded_contents.append(kwargs["contents"])
        if not self._responses:
            return SimpleNamespace(
                text="Shopping objective finished cleanly.",
                function_calls=[],
                usage_metadata=SimpleNamespace(
                    prompt_token_count=40, candidates_token_count=12, total_token_count=52
                ),
            )
        return self._responses.pop(0)


def _fn_resp(name: str, args: dict[str, Any], *, text: str = "") -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        function_calls=[SimpleNamespace(name=name, args=args)],
        usage_metadata=SimpleNamespace(
            prompt_token_count=80, candidates_token_count=25, total_token_count=105
        ),
    )


def _done_resp(summary: str) -> SimpleNamespace:
    return SimpleNamespace(
        text=summary,
        function_calls=[],
        usage_metadata=SimpleNamespace(
            prompt_token_count=60, candidates_token_count=20, total_token_count=80
        ),
    )


def test_runtime_tool_validation_covers_10_tools_and_blocks_unsafe() -> None:
    assert set(RUNTIME_TOOL_NAMES) == {
        "search_products",
        "view_product_details",
        "check_inventory",
        "view_campaign",
        "apply_coupon",
        "add_to_cart",
        "purchase_product",
        "request_return",
        "request_refund",
        "check_loyalty_points",
    }

    name, args = validate_runtime_tool_call(
        "add_to_cart", {"product_id": "US-FASH-001", "quantity": 2}
    )
    assert name == "add_to_cart"
    assert args.model_dump()["quantity"] == 2

    with pytest.raises(AIServiceError) as exc1:
        validate_runtime_tool_call("execute_raw_sql", {"sql": "SELECT 1"})
    assert exc1.value.code == "DISALLOWED_RUNTIME_TOOL"

    with pytest.raises(AIServiceError) as exc2:
        validate_runtime_tool_call("search_products", {"query": "SELECT * FROM users"})
    assert exc2.value.code == "DISALLOWED_RUNTIME_SQL_INPUT"


@pytest.mark.asyncio
async def test_multi_turn_gemini_tool_calling_and_error_recovery(tmp_path: Path) -> None:
    db_file = tmp_path / "gemini_loop.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
    )
    manager = DatabaseManager(settings)
    await init_database(manager)
    try:
        async with manager.session() as session:
            await seed_urbanstyle_data(session)
            await ShopperCohortService(session).generate_and_persist_cohort(
                GeneratePersonaCohortRequest()
            )
            retailer = await resolve_retailer(session)
            web_store = await resolve_store(session, retailer.id, channel_type="ecommerce")

        # Gemini requests invalid tool -> recovers -> adds to cart -> tries disallowed stack ->
        # receives real FIXED rejection -> retries single coupon -> places real SQLite order!
        sdk = _ScriptedMockGeminiSDK(
            [
                _fn_resp("unknown_hack_tool", {"x": 1}, text="Probing unauthorized action."),
                _fn_resp("view_product_details", {"product_id": "US-FASH-001"}),
                _fn_resp("add_to_cart", {"product_id": "US-FASH-001", "quantity": 1}),
                _fn_resp("apply_coupon", {"coupon_codes": ["STYLE20", "VIP500ONCE"]}),
                _fn_resp(
                    "purchase_product",
                    {"coupon_codes": ["STYLE20"], "channel_type": "ecommerce"},
                ),
                _fn_resp("check_loyalty_points", {}),
                _done_resp("Recovered from stacking error and completed real order."),
            ]
        )
        cfg = GeminiConfig(
            api_key=SecretStr("AIzaSyMockLoopKey123456789012345"),
            model="gemini-2.5-flash",
            mode="live",
            timeout_seconds=10.0,
            max_output_tokens=2048,
            temperature=0.2,
            max_retries=0,
            retry_backoff_seconds=0.0,
            fallback_on_error=False,
        )
        client = GeminiClient(cfg, sdk_client=sdk, usage_tracker=AIUsageTracker())
        bus = AsyncEventBus()
        rt_mgr = SimulationRuntimeManager()
        orchestrator = SimulationOrchestrator(
            db_manager=manager,
            settings=settings,
            event_bus=bus,
            runtime_manager=rt_mgr,
            gemini_client=client,
        )

        async with manager.session() as session:
            created = await orchestrator.create_simulation(
                session,
                CreateSimulationRequest(
                    simulation_mode=SimulationMode.FIXED,
                    concurrency_level=1,
                    max_tool_calls_per_shopper=8,
                    shopper_count=1,
                    seed=77,
                ),
            )
            sim_id = created.id
            sess_info = created.sessions[0]

        summary = await orchestrator.start_simulation(sim_id, execute_in_background=False)
        assert summary.status == "COMPLETED"
        assert summary.sessions[0].goal_completed is True
        assert summary.sessions[0].tool_calls_count == 5
        assert summary.sessions[0].error_count == 2  # disallowed tool + rejected stack

        # Verify actual Order persisted in SQLite (no invented purchase)
        async with manager.session() as check_session:
            orders = list(
                (
                    await check_session.scalars(
                        select(Order).where(Order.simulation_id == sim_id)
                    )
                ).all()
            )
            assert len(orders) == 1
            assert orders[0].applied_coupon_codes == ["STYLE20"]

            # Verify public events exclude private reasoning text, while reasoning logs keep it
            pub_events = await orchestrator.list_public_events(check_session, sim_id)
            shopper_events = [ev for ev in pub_events if ev.channel_type != "system"]
            priv_logs = await orchestrator.list_private_reasoning_logs(check_session, sim_id)
            assert len(shopper_events) == 5
            assert any(ev.command_name.startswith("lifecycle_") for ev in pub_events)
            assert len(priv_logs) == 7  # 1 blocked tool + 5 tool calls + 1 completion thought
            assert "reasoning_text" not in pub_events[0].model_dump()
            assert any("COUPON_STACKING_NOT_ALLOWED" in str(ev.payload) for ev in pub_events)
            assert any(log.reasoning_text for log in priv_logs)

        assert web_store.code == "URBANSTYLE_WEB"
        assert sess_info.customer_id
    finally:
        await manager.dispose()


@pytest.mark.asyncio
async def test_20_concurrent_shoppers_simulation_via_api(tmp_path: Path) -> None:
    db_file = tmp_path / "sim20.db"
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
            # Create simulation with 20 independent AI shoppers
            create_res = await client.post(
                "/api/simulations",
                json={
                    "simulation_mode": "VULNERABLE",
                    "concurrency_level": 5,
                    "max_tool_calls_per_shopper": 8,
                    "shopper_timeout_seconds": 30.0,
                    "seed": 2026,
                    "shopper_count": 20,
                },
            )
            assert create_res.status_code == 201
            sim_data = create_res.json()["data"]
            sim_id = sim_data["id"]
            assert len(sim_data["sessions"]) == 20
            assert len({s["id"] for s in sim_data["sessions"]}) == 20
            assert len({s["customer_id"] for s in sim_data["sessions"]}) == 20

            run_res = await client.post(
                f"/api/simulations/{sim_id}/run",
                json={"execute_in_background": False},
            )
            assert run_res.status_code == 200
            finished = run_res.json()["data"]
            assert finished["status"] == "COMPLETED"
            assert finished["total_events"] >= 40
            assert all(s["tool_calls_count"] >= 1 for s in finished["sessions"])

            # Verify public events vs private reasoning separation over HTTP
            events_res = await client.get(f"/api/simulations/{sim_id}/events")
            reasoning_res = await client.get(f"/api/simulations/{sim_id}/reasoning")
            assert events_res.status_code == 200
            assert reasoning_res.status_code == 200
            pub = events_res.json()["data"]
            priv = reasoning_res.json()["data"]
            assert len(pub) == finished["total_events"]
            assert len(priv) >= len(pub)
            assert all("reasoning_text" not in item for item in pub)
            assert all("reasoning_text" in item for item in priv)

            # Verify Cross-Channel Returners exercised return + refund + loyalty check tools
            tool_names_used = {ev["command_name"] for ev in pub}
            assert {
                "view_campaign",
                "search_products",
                "check_inventory",
                "purchase_product",
                "request_return",
                "request_refund",
                "check_loyalty_points",
            }.issubset(tool_names_used)


@pytest.mark.asyncio
async def test_shopper_timeout_and_cooperative_cancellation(tmp_path: Path) -> None:
    db_file = tmp_path / "cancel_timeout.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
    )
    manager = DatabaseManager(settings)
    await init_database(manager)
    try:
        async with manager.session() as session:
            await seed_urbanstyle_data(session)
            await ShopperCohortService(session).generate_and_persist_cohort(
                GeneratePersonaCohortRequest()
            )
            retailer = await resolve_retailer(session)
            web_store = await resolve_store(session, retailer.id, channel_type="ecommerce")

        # 1. Timeout enforcement test using slow mocked Gemini SDK
        slow_sdk = _ScriptedMockGeminiSDK(
            [_fn_resp("search_products", {})],
            delay_per_call=0.35,
        )
        cfg = GeminiConfig(
            api_key=SecretStr("AIzaSyMockTimeoutKey123456789012"),
            model="gemini-2.5-flash",
            mode="live",
            timeout_seconds=5.0,
            max_output_tokens=1024,
            temperature=0.2,
            max_retries=0,
            retry_backoff_seconds=0.0,
            fallback_on_error=False,
        )
        slow_client = GeminiClient(cfg, sdk_client=slow_sdk, usage_tracker=AIUsageTracker())
        bus = AsyncEventBus()
        rt_mgr = SimulationRuntimeManager()
        orchestrator = SimulationOrchestrator(
            db_manager=manager,
            settings=settings,
            event_bus=bus,
            runtime_manager=rt_mgr,
            gemini_client=slow_client,
        )

        async with manager.session() as session:
            sim_to = await orchestrator.create_simulation(
                session,
                CreateSimulationRequest(
                    shopper_timeout_seconds=0.08,
                    shopper_count=1,
                    concurrency_level=1,
                ),
            )

        res_to = await orchestrator.start_simulation(sim_to.id, execute_in_background=False)
        assert res_to.sessions[0].status == "timed_out"

        # 2. Cooperative cancellation on background simulation
        cancel_sdk = _ScriptedMockGeminiSDK(
            [_fn_resp("search_products", {}) for _ in range(10)],
            delay_per_call=0.15,
        )
        cancel_orch = SimulationOrchestrator(
            db_manager=manager,
            settings=settings,
            event_bus=bus,
            runtime_manager=rt_mgr,
            gemini_client=GeminiClient(cfg, sdk_client=cancel_sdk, usage_tracker=AIUsageTracker()),
        )
        async with manager.session() as session:
            sim_cancel = await cancel_orch.create_simulation(
                session,
                CreateSimulationRequest(
                    shopper_timeout_seconds=10.0,
                    max_tool_calls_per_shopper=6,
                    shopper_count=4,
                    concurrency_level=2,
                ),
            )

        await cancel_orch.start_simulation(sim_cancel.id, execute_in_background=True)
        await asyncio.sleep(0.05)

        async with manager.session() as c_session:
            cancelled = await cancel_orch.cancel_simulation(c_session, sim_cancel.id)
        assert cancelled.status == "CANCELLED"

        task = rt_mgr.get_task(sim_cancel.id)
        if task is not None:
            await asyncio.wait_for(task, timeout=2.0)

        async with manager.session() as check_session:
            final_sim = await cancel_orch.get_simulation(check_session, sim_cancel.id)
            assert final_sim.status == "CANCELLED"
            assert await check_session.scalar(select(func.count(Simulation.id))) >= 2
            assert await check_session.scalar(select(func.count(ShopperSessionRecord.id))) == 5
            assert await check_session.scalar(select(func.count(AgentReasoningLog.id))) >= 0
            assert await check_session.scalar(select(func.count(SimulationEvent.id))) >= 0

        # Ensure AutonomousShopperAgent and ShopperRuntimeContext import cleanly
        assert web_store.is_active is True
        assert AutonomousShopperAgent is not None
        assert ShopperRuntimeContext is not None
    finally:
        await manager.dispose()
