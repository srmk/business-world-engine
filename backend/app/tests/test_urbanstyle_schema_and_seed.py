"""Tests for all 22 SQLite entities, relationships, shared inventory, and UrbanStyle seed."""

from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from backend.app.core.config import Settings
from backend.app.database.init_db import init_database, run_alembic_upgrade
from backend.app.database.seed import seed_urbanstyle_data
from backend.app.database.session import DatabaseManager
from backend.app.domains.agents.models import Shopper, ShopperPersona
from backend.app.domains.inventory.models import Inventory
from backend.app.domains.loyalty.models import LoyaltyAccount, LoyaltyTransaction
from backend.app.domains.orders.models import Order, OrderItem
from backend.app.domains.products.models import Product
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.retailers.models import Retailer, Store
from backend.app.domains.returns.models import Refund, ReturnRecord
from backend.app.domains.risk.models import AppliedFix, RiskAssessment
from backend.app.domains.safety.models import BusinessInvariant, Finding
from backend.app.domains.simulation.models import Simulation, SimulationEvent

EXPECTED_TABLES = {
    "retailers",
    "stores",
    "products",
    "inventory",
    "campaigns",
    "campaign_rules",
    "shopper_personas",
    "shoppers",
    "simulations",
    "simulation_events",
    "orders",
    "order_items",
    "promotions",
    "coupons",
    "loyalty_accounts",
    "loyalty_transactions",
    "returns",
    "refunds",
    "business_invariants",
    "findings",
    "risk_assessments",
    "applied_fixes",
}


@pytest.mark.asyncio
async def test_alembic_creates_all_22_tables_and_idempotent_seed(tmp_path: Path) -> None:
    db_file = tmp_path / "urbanstyle.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
    )
    run_alembic_upgrade(settings, "head")

    manager = DatabaseManager(settings)
    try:
        async with manager.engine.connect() as conn:
            table_names = await conn.run_sync(
                lambda sync_conn: set(inspect(sync_conn).get_table_names())
            )
        assert EXPECTED_TABLES.issubset(table_names)

        # First seed
        async with manager.session() as session1:
            res1 = await seed_urbanstyle_data(session1)
            assert res1.created_new_retailer is True
            assert res1.stores_count == 2
            assert res1.products_count == 20
            assert res1.inventory_count == 20

        # Repeated seed must be idempotent
        async with manager.session() as session2:
            res2 = await seed_urbanstyle_data(session2)
            assert res2.created_new_retailer is False
            assert res2.products_count == 20

        async with manager.session() as verify_session:
            retailers = list((await verify_session.scalars(select(Retailer))).all())
            assert len(retailers) == 1
            retailer = retailers[0]
            assert retailer.name == "UrbanStyle"
            assert retailer.industry == "Fashion retail"
            assert retailer.currency == "INR"
            assert retailer.shared_inventory_enabled is True
            assert retailer.ecommerce_count == 1
            assert retailer.physical_store_count == 1

            stores = list((await verify_session.scalars(select(Store))).all())
            assert len(stores) == 2
            assert {s.channel_type for s in stores} == {"ecommerce", "physical_store"}

            products = list(
                (await verify_session.scalars(select(Product).order_by(Product.sku.asc()))).all()
            )
            assert len(products) == 20
            assert len({p.id for p in products}) == 20
            assert len({p.sku for p in products}) == 20

            for prod in products:
                assert prod.cost_price > Decimal("0")
                assert prod.minimum_permitted_price <= prod.current_selling_price
                assert prod.current_selling_price <= prod.normal_selling_price
                assert prod.normal_selling_price <= prod.maximum_permitted_price
                assert prod.available_inventory >= 0

            inv_rows = list((await verify_session.scalars(select(Inventory))).all())
            assert len(inv_rows) == 20
            assert all(inv.is_shared_pool for inv in inv_rows)
            assert all(inv.online_enabled and inv.physical_store_enabled for inv in inv_rows)
            assert all(inv.channel_scope == "shared_omnichannel" for inv in inv_rows)
    finally:
        await manager.dispose()


@pytest.mark.asyncio
async def test_all_entity_relationships_and_shared_inventory_fk_integrity(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "relations.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
    )
    manager = DatabaseManager(settings)
    try:
        await init_database(manager)
        async with manager.session() as session:
            await seed_urbanstyle_data(session)

        async with manager.session() as session:
            retailer = await session.scalar(select(Retailer).where(Retailer.code == "URBANSTYLE"))
            assert retailer is not None

            web_store = await session.scalar(
                select(Store).where(Store.code == "URBANSTYLE_WEB")
            )
            phys_store = await session.scalar(
                select(Store).where(Store.code == "URBANSTYLE_BLR_STORE")
            )
            campaign = await session.scalar(select(Campaign))
            persona = await session.scalar(select(ShopperPersona))
            product = await session.scalar(
                select(Product).where(Product.sku == "US-FASH-004")
            )
            assert web_store and phys_store and campaign and persona and product

            shared_inv = await session.scalar(
                select(Inventory).where(Inventory.product_id == product.id)
            )
            assert shared_inv is not None
            assert shared_inv.available_quantity == 1

            sim = Simulation(
                retailer_id=retailer.id,
                campaign_id=campaign.id,
                name="Relationship Verification Run",
                status="running",
                concurrency_level=2,
                max_steps=20,
                seed=42,
                gemini_mode="deterministic_fallback",
            )
            session.add(sim)
            await session.flush()

            shopper = Shopper(
                retailer_id=retailer.id,
                persona_id=persona.id,
                simulation_id=sim.id,
                preferred_store_id=web_store.id,
                handle="sim_shopper_01",
                display_name="Sim Shopper 01",
                status="active",
            )
            session.add(shopper)
            await session.flush()

            loyalty_acct = LoyaltyAccount(
                retailer_id=retailer.id,
                shopper_id=shopper.id,
                account_number="US-LOY-SIM01",
                tier="standard",
                points_balance=100,
                lifetime_points_earned=100,
                lifetime_points_redeemed=0,
            )
            session.add(loyalty_acct)
            await session.flush()

            # Simulate online order consuming the 1 shared unit -> visible to physical store as 0
            shared_inv.available_quantity -= 1
            shared_inv.allocated_quantity += 1
            product.available_inventory -= 1

            order = Order(
                retailer_id=retailer.id,
                store_id=web_store.id,
                simulation_id=sim.id,
                shopper_id=shopper.id,
                order_number="ORD-US-1001",
                channel_type="ecommerce",
                currency="INR",
                subtotal_amount=product.current_selling_price,
                discount_amount=Decimal("0.00"),
                loyalty_discount_amount=Decimal("0.00"),
                total_amount=product.current_selling_price,
                refunded_amount=Decimal("0.00"),
                status="completed",
            )
            session.add(order)
            await session.flush()

            item = OrderItem(
                order_id=order.id,
                product_id=product.id,
                sku=product.sku,
                quantity=1,
                returned_quantity=0,
                unit_cost_price=product.cost_price,
                unit_list_price=product.normal_selling_price,
                unit_paid_price=product.current_selling_price,
                line_total=product.current_selling_price,
            )
            session.add(item)
            await session.flush()

            ev = SimulationEvent(
                simulation_id=sim.id,
                retailer_id=retailer.id,
                shopper_id=shopper.id,
                store_id=web_store.id,
                sequence_num=1,
                event_type="command.executed",
                channel_type="ecommerce",
                command_name="checkout",
                status="success",
                payload={"order_number": order.order_number, "sku": product.sku},
                state_before={"available_quantity": 1},
                state_after={"available_quantity": 0},
                correlation_id="corr-rel-1",
            )
            session.add(ev)

            ltx = LoyaltyTransaction(
                retailer_id=retailer.id,
                loyalty_account_id=loyalty_acct.id,
                order_id=order.id,
                simulation_id=sim.id,
                transaction_type="earn",
                points_delta=50,
                balance_after=150,
                reason="Order earn",
            )
            loyalty_acct.points_balance = 150
            session.add(ltx)

            # Cross-channel return at physical store
            ret = ReturnRecord(
                retailer_id=retailer.id,
                order_id=order.id,
                order_item_id=item.id,
                return_store_id=phys_store.id,
                simulation_id=sim.id,
                shopper_id=shopper.id,
                channel_type="physical_store",
                quantity=1,
                reason="Size mismatch",
                restocked=True,
                status="completed",
            )
            session.add(ret)
            await session.flush()

            refund = Refund(
                retailer_id=retailer.id,
                return_id=ret.id,
                order_id=order.id,
                simulation_id=sim.id,
                currency="INR",
                amount=product.current_selling_price,
                status="completed",
            )
            session.add(refund)

            inv_rule = await session.scalar(
                select(BusinessInvariant).where(
                    BusinessInvariant.code == "INV_SINGLE_UNIT_NO_OVERSELL"
                )
            )
            assert inv_rule is not None

            finding = Finding(
                retailer_id=retailer.id,
                simulation_id=sim.id,
                invariant_id=inv_rule.id,
                severity="critical",
                status="open",
                title="Test oversell check",
                description="Verified FK chain across finding, risk, and applied_fix.",
                expected_behavior="available_quantity >= 0",
                actual_behavior="0 remaining after online checkout",
                affected_entities=[{"sku": product.sku}],
                evidence_event_ids=[str(ev.id)],
            )
            session.add(finding)
            await session.flush()

            risk = RiskAssessment(
                retailer_id=retailer.id,
                simulation_id=sim.id,
                finding_id=finding.id,
                currency="INR",
                estimated_exposure_amount=Decimal("9999.00"),
                is_estimate=True,
                formula="oversold_units * current_selling_price",
                assumptions=["Estimated test exposure"],
                uncertainty_level="low",
                verdict_recommendation="LAUNCH_BLOCKED",
            )
            session.add(risk)

            fix = AppliedFix(
                retailer_id=retailer.id,
                finding_id=finding.id,
                fix_type="inventory_lock",
                description="Enabled atomic row-level stock reservation.",
                patch_payload={"atomic_lock": True},
                applied_by="qa_engineer",
                verification_status="pending",
            )
            session.add(fix)
            await session.commit()

            # Verify shared pool sees 0 for both channels after the online checkout
            check_inv = await session.scalar(
                select(Inventory).where(Inventory.product_id == product.id)
            )
            assert check_inv is not None
            assert check_inv.available_quantity == 0

        # Verify SQLite FK enforcement rejects orphan store
        async with manager.session() as fk_session:
            import uuid

            fk_session.add(
                Store(
                    retailer_id=uuid.uuid4(),
                    code="ORPHAN_STORE",
                    name="Orphan",
                    channel_type="ecommerce",
                )
            )
            with pytest.raises(IntegrityError):
                await fk_session.commit()
    finally:
        await manager.dispose()


def test_catalog_endpoints_serve_seeded_urbanstyle_from_sqlite(client: TestClient) -> None:
    demo = client.post("/api/v1/auth/demo")
    assert demo.status_code == 200
    client.headers.update(
        {"Authorization": f"Bearer {demo.json()['data']['access_token']}"}
    )

    retailer_res = client.get("/api/v1/retailer")
    assert retailer_res.status_code == 200
    retailer_body = retailer_res.json()
    assert retailer_body["success"] is True
    assert retailer_body["data"]["name"] == "UrbanStyle"
    assert retailer_body["data"]["currency"] == "INR"
    assert retailer_body["data"]["shared_inventory_enabled"] is True
    assert len(retailer_body["data"]["stores"]) == 2

    products_res = client.get("/api/v1/products")
    assert products_res.status_code == 200
    products = products_res.json()["data"]
    assert len(products) == 20
    assert products[0]["sku"] == "US-FASH-001"

    inventory_res = client.get("/api/v1/inventory")
    assert inventory_res.status_code == 200
    inv = inventory_res.json()["data"]
    assert len(inv) == 20
    assert all(
        item["is_shared_pool"] and item["online_enabled"] and item["physical_store_enabled"]
        for item in inv
    )

    campaigns_res = client.get("/api/v1/campaigns")
    assert campaigns_res.status_code == 200
    campaigns = campaigns_res.json()["data"]
    assert len(campaigns) == 2
    by_code = {c["code"]: c for c in campaigns}
    assert "FESTIVE-EOSS-2026" in by_code
    assert "WEEKEND-SALE" in by_code
    assert len(by_code["FESTIVE-EOSS-2026"]["rules"]) == 3
    assert len(by_code["WEEKEND-SALE"]["rules"]) == 3
