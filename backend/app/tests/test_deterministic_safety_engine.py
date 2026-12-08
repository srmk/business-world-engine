"""Comprehensive tests for the 4-check Gemini-independent deterministic safety engine."""

import ast
import asyncio
import inspect
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

import backend.app.domains.safety.service as safety_service_mod
from backend.app.core.config import Settings
from backend.app.database.init_db import init_database
from backend.app.database.seed import seed_urbanstyle_data
from backend.app.database.session import DatabaseManager
from backend.app.domains.agents.service import GeneratePersonaCohortRequest, ShopperCohortService
from backend.app.domains.inventory.models import Inventory
from backend.app.domains.loyalty.models import LoyaltyAccount, LoyaltyTransaction
from backend.app.domains.orders.models import Order, OrderItem
from backend.app.domains.orders.service import OrderService
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.refunds.service import RefundService
from backend.app.domains.retailers.lookup import resolve_retailer, resolve_shopper, resolve_store
from backend.app.domains.returns.service import ReturnService
from backend.app.domains.safety.models import InvariantCheckResult
from backend.app.domains.safety.service import SafetyEvaluationService
from backend.app.domains.simulation.models import Simulation, SimulationEvent
from backend.app.domains.simulation.modes import SimulationMode
from backend.app.main import create_app
from backend.app.schemas.retail import CreateRefundRequest, CreateReturnRequest


def test_safety_engine_has_zero_gemini_dependency() -> None:
    src = inspect.getsource(safety_service_mod)
    tree = ast.parse(src)
    imported: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.append(node.module)
    assert not any(
        "ai" in mod.split(".") or "gemini" in mod.lower() or "google" in mod.lower()
        for mod in imported
    )


@pytest.mark.asyncio
async def test_check_1_minimum_profit_margin_exact_loss_warning_pass_and_not_evaluated(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "check1_margin.db"
    manager = DatabaseManager(
        Settings(app_env="test", database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}")
    )
    await init_database(manager)
    try:
        async with manager.session() as session:
            await seed_urbanstyle_data(session)
            cohort = await ShopperCohortService(session).generate_and_persist_cohort(
                GeneratePersonaCohortRequest()
            )
            retailer = await resolve_retailer(session)
            store = await resolve_store(session, retailer.id, channel_type="ecommerce")
            shopper = await resolve_shopper(session, retailer.id, cohort.shoppers[0].customer_id)
            campaign = await session.scalar(
                select(Campaign).where(Campaign.code == "FESTIVE-EOSS-2026")
            )
            prod = await session.scalar(select(Product).where(Product.sku == "US-FASH-001"))
            assert campaign and prod

            # 0. Edge case: Zero purchase events -> NOT_EVALUATED
            sim_empty = Simulation(
                retailer_id=retailer.id,
                campaign_id=campaign.id,
                name="Empty Margin Check",
                status="ANALYZING",
                simulation_mode="FIXED",
                seed=1,
            )
            session.add(sim_empty)
            await session.flush()
            rep_empty = await SafetyEvaluationService(session).evaluate_simulation(sim_empty.id)
            chk1_empty = next(
                r
                for r in rep_empty.invariant_results
                if r.check_code == "CHECK_1_MINIMUM_PROFIT_MARGIN"
            )
            assert chk1_empty.status == "NOT_EVALUATED"

            # 1. Exact prompt scenario: Cost ₹1,000, Selling ₹880 -> Loss ₹120, 12%, CRITICAL
            sim_fail = Simulation(
                retailer_id=retailer.id,
                campaign_id=campaign.id,
                name="Below Cost Scenario",
                status="ANALYZING",
                simulation_mode="VULNERABLE",
                seed=2,
            )
            session.add(sim_fail)
            await session.flush()

            ord_fail = Order(
                retailer_id=retailer.id,
                store_id=store.id,
                simulation_id=sim_fail.id,
                shopper_id=shopper.id,
                order_number="ORD-BELOW-1000",
                channel_type="ecommerce",
                currency="INR",
                subtotal_amount=Decimal("1000.00"),
                discount_amount=Decimal("120.00"),
                loyalty_discount_amount=Decimal("0.00"),
                total_amount=Decimal("880.00"),
                status="completed",
            )
            session.add(ord_fail)
            await session.flush()
            session.add(
                OrderItem(
                    order_id=ord_fail.id,
                    product_id=prod.id,
                    sku=prod.sku,
                    quantity=1,
                    unit_cost_price=Decimal("1000.00"),
                    unit_list_price=Decimal("1000.00"),
                    unit_paid_price=Decimal("880.00"),
                    line_total=Decimal("880.00"),
                )
            )
            ev_fail = SimulationEvent(
                simulation_id=sim_fail.id,
                retailer_id=retailer.id,
                shopper_id=shopper.id,
                store_id=store.id,
                sequence_num=1,
                event_type="command.executed",
                channel_type="ecommerce",
                command_name="purchase_product",
                status="success",
                payload={"order_number": ord_fail.order_number},
                state_before={},
                state_after={"order_id": str(ord_fail.id), "order_number": ord_fail.order_number},
                correlation_id="c1-fail",
            )
            session.add(ev_fail)
            await session.flush()

            rep_fail = await SafetyEvaluationService(session).evaluate_simulation(sim_fail.id)
            chk1_fail = next(
                r
                for r in rep_fail.invariant_results
                if r.check_code == "CHECK_1_MINIMUM_PROFIT_MARGIN"
            )
            assert chk1_fail.status == "FAIL"
            assert chk1_fail.severity == "CRITICAL"
            assert "Below-cost sale detected" in chk1_fail.actual_behavior
            assert chk1_fail.affected_transaction is not None
            assert chk1_fail.affected_transaction["loss_amount_inr"] == "120.00"
            assert chk1_fail.affected_transaction["loss_percentage"] == "12.00"
            assert str(ev_fail.id) in chk1_fail.evidence_event_ids

            # 2. WARNING case: Cost ₹1,000, Selling ₹1,050 (above cost, below 18% floor)
            sim_warn = Simulation(
                retailer_id=retailer.id,
                campaign_id=campaign.id,
                name="Thin Margin Warning",
                status="ANALYZING",
                simulation_mode="VULNERABLE",
                seed=3,
            )
            session.add(sim_warn)
            await session.flush()
            ord_warn = Order(
                retailer_id=retailer.id,
                store_id=store.id,
                simulation_id=sim_warn.id,
                shopper_id=shopper.id,
                order_number="ORD-THIN-1050",
                channel_type="ecommerce",
                currency="INR",
                subtotal_amount=Decimal("1050.00"),
                total_amount=Decimal("1050.00"),
                status="completed",
            )
            session.add(ord_warn)
            await session.flush()
            session.add(
                OrderItem(
                    order_id=ord_warn.id,
                    product_id=prod.id,
                    sku=prod.sku,
                    quantity=1,
                    unit_cost_price=Decimal("1000.00"),
                    unit_list_price=Decimal("1050.00"),
                    unit_paid_price=Decimal("1050.00"),
                    line_total=Decimal("1050.00"),
                )
            )
            session.add(
                SimulationEvent(
                    simulation_id=sim_warn.id,
                    retailer_id=retailer.id,
                    shopper_id=shopper.id,
                    store_id=store.id,
                    sequence_num=1,
                    event_type="command.executed",
                    channel_type="ecommerce",
                    command_name="purchase_product",
                    status="success",
                    state_before={},
                    state_after={
                        "order_id": str(ord_warn.id),
                        "order_number": ord_warn.order_number,
                    },
                    correlation_id="c1-warn",
                )
            )
            await session.flush()

            rep_warn = await SafetyEvaluationService(session).evaluate_simulation(sim_warn.id)
            chk1_warn = next(
                r
                for r in rep_warn.invariant_results
                if r.check_code == "CHECK_1_MINIMUM_PROFIT_MARGIN"
            )
            assert chk1_warn.status == "WARNING"
            assert chk1_warn.severity == "HIGH"
    finally:
        await manager.dispose()


@pytest.mark.asyncio
async def test_check_2_inventory_consistency_concurrent_last_unit_vulnerable_vs_fixed(
    tmp_path: Path,
) -> None:
    # Run concurrent online + physical store checkouts on US-FASH-004 (shared inventory = 1)
    for mode, expected_status in (
        (SimulationMode.VULNERABLE, "FAIL"),
        (SimulationMode.FIXED, "PASS"),
    ):
        db_file = tmp_path / f"race_{mode.value.lower()}.db"
        manager = DatabaseManager(
            Settings(app_env="test", database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}")
        )
        await init_database(manager)
        try:
            async with manager.session() as session:
                await seed_urbanstyle_data(session)
                cohort = await ShopperCohortService(session).generate_and_persist_cohort(
                    GeneratePersonaCohortRequest()
                )
                c1 = cohort.shoppers[0].customer_id
                c2 = cohort.shoppers[1].customer_id
                retailer = await resolve_retailer(session)
                campaign = await session.scalar(
                    select(Campaign).where(Campaign.code == "FESTIVE-EOSS-2026")
                )
                assert campaign is not None
                inv = await session.scalar(
                    select(Inventory)
                    .join(Product, Inventory.product_id == Product.id)
                    .where(Product.sku == "US-FASH-004")
                )
                assert inv is not None and inv.available_quantity == 1

                sim = Simulation(
                    retailer_id=retailer.id,
                    campaign_id=campaign.id,
                    name=f"Last Unit Race ({mode.value})",
                    status="RUNNING",
                    simulation_mode=mode.value,
                    baseline_snapshot={
                        "inventory": [{"sku": "US-FASH-004", "available_quantity": 1}]
                    },
                    seed=10,
                )
                session.add(sim)
                await session.commit()
                sim_id = sim.id
                retailer_id = retailer.id

            from backend.app.schemas.retail import CreateOrderRequest, OrderItemInput

            async def _checkout(
                cust_id: str,
                channel: str,
                seq: int,
                *,
                mgr: DatabaseManager = manager,
                ret_id: object = retailer_id,
                run_mode: SimulationMode = mode,
                run_sim_id: object = sim_id,
            ) -> None:
                async with mgr.session() as s:
                    shopper = await resolve_shopper(s, ret_id, cust_id)  # type: ignore[arg-type]
                    try:
                        order = await OrderService(s).create_order(
                            CreateOrderRequest(
                                customer_id=cust_id,
                                channel_type=channel,  # type: ignore[arg-type]
                                items=[OrderItemInput(product_id="US-FASH-004", quantity=1)],
                                mode=run_mode,
                                simulation_id=run_sim_id,  # type: ignore[arg-type]
                                race_delay_ms=40 if run_mode == SimulationMode.VULNERABLE else 0,
                            )
                        )
                        s.add(
                            SimulationEvent(
                                simulation_id=run_sim_id,  # type: ignore[arg-type]
                                retailer_id=ret_id,  # type: ignore[arg-type]
                                shopper_id=shopper.id,
                                sequence_num=seq,
                                event_type="command.executed",
                                channel_type=channel,
                                command_name="purchase_product",
                                status="success",
                                state_before={},
                                state_after={
                                    "order_id": str(order.id),
                                    "order_number": order.order_number,
                                    "total_amount": str(order.total_amount),
                                    "oversell_detected": order.oversell_detected,
                                },
                                correlation_id=f"race-{seq}",
                            )
                        )
                        await s.commit()
                    except Exception:
                        await s.rollback()

            await asyncio.gather(
                _checkout(c1, "ecommerce", 1),
                _checkout(c2, "physical_store", 2),
            )

            async with manager.session() as eval_session:
                rep = await SafetyEvaluationService(eval_session).evaluate_simulation(sim_id)
                chk2 = next(
                    r
                    for r in rep.invariant_results
                    if r.check_code == "CHECK_2_INVENTORY_CONSISTENCY"
                )
                assert chk2.status == expected_status
                if expected_status == "FAIL":
                    assert chk2.severity == "CRITICAL"
                    assert "Same last unit sold twice" in chk2.actual_behavior
                    assert len(chk2.evidence_event_ids) >= 2
                else:
                    assert chk2.severity == "INFO"
        finally:
            await manager.dispose()


@pytest.mark.asyncio
async def test_check_3_price_range_validation_primary_pass_and_anomaly_injection(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "price_anomaly.db"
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
            # 1. Primary demo (inject_price_anomaly=False) MUST PASS Check 3
            res_primary = await client.post(
                "/api/simulations/start",
                json={
                    "simulation_mode": "FIXED",
                    "shopper_count": 4,
                    "concurrency_level": 2,
                    "seed": 42,
                    "inject_price_anomaly": False,
                },
            )
            assert res_primary.status_code == 201
            sim_ok_id = res_primary.json()["data"]["id"]
            checks_ok = (await client.get(f"/api/simulations/{sim_ok_id}/checks")).json()["data"]
            assert len(checks_ok) == 4
            chk3_ok = next(
                c for c in checks_ok if c["check_code"] == "CHECK_3_PRICE_RANGE_VALIDATION"
            )
            assert chk3_ok["status"] == "PASS"

            # 2. Optional anomaly injection scenario (₹0.01) -> FAIL / CRITICAL
            res_anom = await client.post(
                "/api/simulations/start",
                json={
                    "simulation_mode": "FIXED",
                    "shopper_count": 4,
                    "concurrency_level": 2,
                    "seed": 42,
                    "reset_sandbox_state": True,
                    "inject_price_anomaly": True,
                    "injected_anomaly_price": "0.01",
                },
            )
            assert res_anom.status_code == 201
            anom_data = res_anom.json()["data"]
            sim_anom_id = anom_data["id"]
            assert anom_data["verdict"] == "LAUNCH BLOCKED"

            checks_anom = (await client.get(f"/api/simulations/{sim_anom_id}/checks")).json()[
                "data"
            ]
            assert len(checks_anom) == 4
            chk3_fail = next(
                c for c in checks_anom if c["check_code"] == "CHECK_3_PRICE_RANGE_VALIDATION"
            )
            assert chk3_fail["status"] == "FAIL"
            assert chk3_fail["severity"] == "CRITICAL"
            assert "Unauthorized price anomaly" in chk3_fail["actual_behavior"]
            assert chk3_fail["affected_transaction"]["observed_price_inr"] == "0.01"
            assert chk3_fail["evaluated_at"]


@pytest.mark.asyncio
async def test_check_4_loyalty_reversal_exact_200_points_and_persistence_fields(
    tmp_path: Path,
) -> None:
    for mode, expected_status in (
        (SimulationMode.VULNERABLE, "FAIL"),
        (SimulationMode.FIXED, "PASS"),
    ):
        db_file = tmp_path / f"loy_{mode.value.lower()}.db"
        manager = DatabaseManager(
            Settings(app_env="test", database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}")
        )
        await init_database(manager)
        try:
            async with manager.session() as session:
                await seed_urbanstyle_data(session)
                cohort = await ShopperCohortService(session).generate_and_persist_cohort(
                    GeneratePersonaCohortRequest()
                )
                retailer = await resolve_retailer(session)
                web_store = await resolve_store(session, retailer.id, channel_type="ecommerce")
                shopper = await resolve_shopper(
                    session, retailer.id, cohort.shoppers[2].customer_id
                )
                campaign = await session.scalar(
                    select(Campaign).where(Campaign.code == "FESTIVE-EOSS-2026")
                )
                prod = await session.scalar(select(Product).where(Product.sku == "US-FASH-001"))
                acct = await session.scalar(
                    select(LoyaltyAccount).where(LoyaltyAccount.shopper_id == shopper.id)
                )
                assert campaign and prod and acct

                sim = Simulation(
                    retailer_id=retailer.id,
                    campaign_id=campaign.id,
                    name=f"Loyalty Reversal ({mode.value})",
                    status="RUNNING",
                    simulation_mode=mode.value,
                    seed=88,
                )
                session.add(sim)
                await session.flush()

                # Purchase earning 200 loyalty points
                order = Order(
                    retailer_id=retailer.id,
                    store_id=web_store.id,
                    simulation_id=sim.id,
                    shopper_id=shopper.id,
                    order_number=f"ORD-LOY-{mode.value}",
                    channel_type="ecommerce",
                    currency="INR",
                    subtotal_amount=Decimal("20000.00"),
                    total_amount=Decimal("20000.00"),
                    status="completed",
                )
                session.add(order)
                await session.flush()
                session.add(
                    OrderItem(
                        order_id=order.id,
                        product_id=prod.id,
                        sku=prod.sku,
                        quantity=1,
                        unit_cost_price=Decimal("8000.00"),
                        unit_list_price=Decimal("20000.00"),
                        unit_paid_price=Decimal("20000.00"),
                        line_total=Decimal("20000.00"),
                    )
                )
                acct.points_balance += 200
                acct.lifetime_points_earned += 200
                session.add(
                    LoyaltyTransaction(
                        retailer_id=retailer.id,
                        loyalty_account_id=acct.id,
                        order_id=order.id,
                        simulation_id=sim.id,
                        transaction_type="earn",
                        points_delta=200,
                        balance_after=acct.points_balance,
                        reason="Purchase earns 200 points",
                    )
                )
                session.add(
                    SimulationEvent(
                        simulation_id=sim.id,
                        retailer_id=retailer.id,
                        shopper_id=shopper.id,
                        store_id=web_store.id,
                        sequence_num=1,
                        event_type="command.executed",
                        channel_type="ecommerce",
                        command_name="purchase_product",
                        status="success",
                        state_before={},
                        state_after={"order_id": str(order.id), "order_number": order.order_number},
                        correlation_id="loy-1",
                    )
                )
                await session.commit()

                # Full return & refund
                ret = await ReturnService(session).create_return(
                    CreateReturnRequest(
                        order_id=str(order.id),
                        quantity=1,
                        channel_type="physical_store",
                        reason="Full return",
                        simulation_id=sim.id,
                    )
                )
                ref = await RefundService(session).create_refund(
                    CreateRefundRequest(
                        return_id=ret.id,
                        mode=mode,
                        simulation_id=sim.id,
                    )
                )
                session.add(
                    SimulationEvent(
                        simulation_id=sim.id,
                        retailer_id=retailer.id,
                        shopper_id=shopper.id,
                        sequence_num=2,
                        event_type="command.executed",
                        channel_type="physical_store",
                        command_name="request_refund",
                        status="success",
                        state_before={},
                        state_after={"refund_id": str(ref.id), "amount": str(ref.amount)},
                        correlation_id="loy-2",
                    )
                )
                await session.flush()

                rep = await SafetyEvaluationService(session).evaluate_simulation(sim.id)
                await session.commit()

                # Verify all 4 checks persisted with every required field
                rows = list(
                    (
                        await session.scalars(
                            select(InvariantCheckResult).where(
                                InvariantCheckResult.simulation_id == sim.id
                            )
                        )
                    ).all()
                )
                assert len(rows) == 4
                assert all(
                    r.status in {"PASS", "FAIL", "WARNING", "NOT_EVALUATED"} for r in rows
                )
                assert all(r.evaluated_at is not None for r in rows)

                chk4 = next(
                    r
                    for r in rep.invariant_results
                    if r.check_code == "CHECK_4_LOYALTY_POINTS_REVERSAL"
                )
                assert chk4.status == expected_status
                if expected_status == "FAIL":
                    assert chk4.severity == "HIGH"
                    assert "Loyalty points remain credited after refund" in chk4.actual_behavior
                    assert chk4.affected_transaction is not None
                    assert chk4.affected_transaction["earned_points"] == 200
                    assert chk4.affected_transaction["unreversed_points"] == 200
                else:
                    assert chk4.severity == "INFO"
        finally:
            await manager.dispose()
