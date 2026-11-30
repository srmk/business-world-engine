"""Concurrency, transaction consistency, idempotency, rollback, and reset tests."""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from ai.schemas.scenario import ScenarioPayload
from backend.app.core.config import Settings
from backend.app.infrastructure.db.session import DatabaseManager
from backend.app.modules.canonical_data.models import (
    Coupon,
    DigitalTwinSnapshot,
    InventoryPosition,
    LoyaltyAccount,
    Price,
    Product,
    ProductVariant,
    Promotion,
)
from backend.app.modules.configurations.models import (
    BusinessConfiguration,
    BusinessConfigurationVersion,
)
from backend.app.modules.tenants.models import Tenant
from simulation.actors.runner import VirtualActorRunner
from simulation.commands.schemas import CommandRequest
from simulation.digital_twin.manager import DigitalTwinManager
from simulation.digital_twin.models import (
    TwinInventoryPosition,
    TwinOrder,
    TwinRefund,
    TwinTraceEvent,
)
from simulation.transactions.engine import TransactionEngine


def _baseline_policy(
    *,
    allow_stacking: bool = False,
    allow_coupon_with_promo: bool = False,
    loyalty_enabled: bool = True,
    safety_stock: int = 0,
) -> dict[str, Any]:
    return {
        "pricing_cost": {
            "minimum_selling_price": "10.00",
            "require_cost_basis_for_margin": True,
            "allow_sale_below_cost": False,
            "max_price_change_pct": "50.00",
        },
        "margin_thresholds": {
            "minimum_net_margin_pct": "15.00",
            "warning_margin_pct": "20.00",
        },
        "discount_limits": {
            "max_item_discount_pct": "40.00",
            "max_order_discount_pct": "40.00",
            "max_order_discount_amount": "200.00",
        },
        "promotion_compatibility": {
            "allow_promotion_stacking": allow_stacking,
            "incompatible_promotion_pairs": [["VIP20", "FLASH30"]],
            "stacking_priority_mode": "highest_priority_first",
        },
        "coupon_rules": {
            "max_coupons_per_order": 1,
            "allow_coupon_with_promotion": allow_coupon_with_promo,
            "enforce_single_use_atomicity": True,
            "enforce_validity_window": True,
        },
        "inventory_policy": {
            "availability_formula": "on_hand_minus_reserved_allocated_safety",
            "allow_negative_available_to_sell": False,
            "reservation_ttl_seconds": 900,
            "concurrency_control_mode": "atomic_row_lock",
            "default_safety_stock": safety_stock,
        },
        "order_checkout": {
            "max_quantity_per_sku": 10,
            "max_order_total": "5000.00",
            "require_reservation_before_commit": True,
            "allow_partial_fulfillment": False,
        },
        "return_refund": {
            "return_window_days": 30,
            "allow_partial_returns": True,
            "max_refund_exceeds_paid_amount": False,
            "idempotent_refund_enforcement": True,
            "restock_on_return": True,
        },
        "loyalty_rules": {
            "loyalty_enabled": loyalty_enabled,
            "earn_points_per_currency_unit": "1.00" if loyalty_enabled else None,
            "point_redemption_value": "0.01" if loyalty_enabled else None,
            "allow_loyalty_with_coupons": True,
            "reverse_points_on_return": "proportional",
        },
        "overrides": {"channel_overrides": [], "location_overrides": []},
    }


def _setup_twin(
    tmp_path: Path,
    *,
    on_hand: int = 1,
    policy_override: dict[str, Any] | None = None,
) -> tuple[DatabaseManager, uuid.UUID, uuid.UUID]:
    db_file = tmp_path / "twin_race.db"
    db_url = f"sqlite+pysqlite:///{db_file}"
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    settings = Settings(
        app_env="test",
        database_url=db_url,
        redis_url="redis://localhost:6379/15",
        object_storage_dir=str(tmp_path / "storage"),
        jwt_secret_key="test-jwt-secret-key-at-least-32-characters-long",
    )
    db_manager = DatabaseManager(settings)
    session = db_manager.session()
    try:
        tenant = Tenant(name="Race Retail", slug="race-retail", status="active")
        session.add(tenant)
        session.flush()

        prod = Product(
            tenant_id=tenant.id,
            source_system="csv",
            source_record_id="P-1",
            sku_code="SHOE-LAST",
            name="Limited Runner",
        )
        session.add(prod)
        session.flush()

        session.add(
            ProductVariant(
                tenant_id=tenant.id,
                source_system="csv",
                source_record_id="V-1",
                product_id=prod.id,
                source_product_id="P-1",
                sku="SHOE-LAST-1",
                title="Limited Runner Size 10",
            )
        )
        session.add(
            InventoryPosition(
                tenant_id=tenant.id,
                source_system="csv",
                source_record_id="INV-1",
                sku="SHOE-LAST-1",
                location_code="NYC-01",
                on_hand=on_hand,
                reserved=0,
                allocated=0,
                safety_stock=0,
            )
        )
        for ch in ("ONLINE", "POS"):
            session.add(
                Price(
                    tenant_id=tenant.id,
                    source_system="csv",
                    source_record_id=f"PR-{ch}",
                    sku="SHOE-LAST-1",
                    channel_code=ch,
                    currency="USD",
                    list_price=Decimal("100.00"),
                    sale_price=Decimal("100.00"),
                    cost_basis=Decimal("50.00"),
                )
            )
        session.add(
            Promotion(
                tenant_id=tenant.id,
                source_system="csv",
                source_record_id="PM-1",
                code="VIP20",
                name="VIP 20%",
                discount_type="percentage",
                discount_value=Decimal("20.00"),
                stackable=True,
                priority=10,
            )
        )
        session.add(
            Promotion(
                tenant_id=tenant.id,
                source_system="csv",
                source_record_id="PM-2",
                code="FLASH30",
                name="Flash 30%",
                discount_type="percentage",
                discount_value=Decimal("30.00"),
                stackable=True,
                priority=20,
            )
        )
        session.add(
            Promotion(
                tenant_id=tenant.id,
                source_system="csv",
                source_record_id="PM-BAD",
                code="DEEP95",
                name="Deep 95% Margin Breaker",
                discount_type="percentage",
                discount_value=Decimal("95.00"),
                stackable=False,
                priority=5,
            )
        )
        session.add(
            Coupon(
                tenant_id=tenant.id,
                source_system="csv",
                source_record_id="CP-1",
                code="ONCE-ONLY",
                promotion_code="VIP20",
                max_uses=1,
                per_customer_limit=1,
                single_use=True,
            )
        )
        session.add(
            LoyaltyAccount(
                tenant_id=tenant.id,
                source_system="csv",
                source_record_id="LA-1",
                external_customer_ref="loyal_buyer",
                points_balance=500,
            )
        )
        snapshot = DigitalTwinSnapshot(
            tenant_id=tenant.id,
            name="Baseline Snap",
            status="ready",
            content_hash="a" * 64,
            domain_counts={"product_variants": 1, "inventory": 1, "prices": 2},
        )
        session.add(snapshot)

        cfg = BusinessConfiguration(tenant_id=tenant.id, name="Baseline Policy")
        session.add(cfg)
        session.flush()
        cfg_ver = BusinessConfigurationVersion(
            tenant_id=tenant.id,
            configuration_id=cfg.id,
            version_number=1,
            status="published",
            policy_payload=policy_override or _baseline_policy(),
            change_reason="Published for Phase 7 tests",
            content_hash="b" * 64,
        )
        session.add(cfg_ver)
        session.flush()

        ws = DigitalTwinManager().create_workspace_from_snapshot(
            session,
            tenant_id=tenant.id,
            snapshot_id=snapshot.id,
            business_configuration_version_id=cfg_ver.id,
            name="Test Twin",
            seed=42,
        )
        session.commit()
        return db_manager, tenant.id, ws.id
    finally:
        session.close()


def test_critical_concurrent_online_and_pos_checkout_for_final_unit(tmp_path: Path) -> None:
    """One SKU, one unit, concurrent online + POS checkout -> at most one sale succeeds."""
    db_manager, tenant_id, twin_id = _setup_twin(tmp_path, on_hand=1)
    try:
        engine = TransactionEngine(session_factory=db_manager.session)
        barrier = threading.Barrier(2, timeout=10.0)

        def run_checkout(actor_key: str, channel_type: str) -> Any:
            barrier.wait()
            req = CommandRequest(
                command_name="checkout",
                actor_key=actor_key,
                channel_type="online" if channel_type == "online" else "pos",
                location_code="NYC-01",
                parameters={"sku": "SHOE-LAST-1", "quantity": 1},
            )
            return engine.execute(tenant_id=tenant_id, twin_id=twin_id, request=req)

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_online = pool.submit(run_checkout, "online_shopper", "online")
            f_pos = pool.submit(run_checkout, "pos_shopper", "pos")
            r_online = f_online.result()
            r_pos = f_pos.result()

        statuses = sorted([r_online.result_status, r_pos.result_status])
        assert statuses == ["rejected", "success"], (r_online, r_pos)
        loser = r_online if r_online.result_status == "rejected" else r_pos
        assert loser.error_code == "INSUFFICIENT_STOCK"

        check_db = db_manager.session()
        try:
            pos = check_db.scalar(
                select(TwinInventoryPosition).where(
                    TwinInventoryPosition.twin_id == twin_id,
                    TwinInventoryPosition.sku == "SHOE-LAST-1",
                )
            )
            assert pos is not None
            assert pos.on_hand == 0
            assert pos.reserved == 0

            orders = list(
                check_db.scalars(select(TwinOrder).where(TwinOrder.twin_id == twin_id)).all()
            )
            assert len(orders) == 1

            traces = list(
                check_db.scalars(
                    select(TwinTraceEvent).where(TwinTraceEvent.twin_id == twin_id)
                ).all()
            )
            assert len(traces) == 2
        finally:
            check_db.close()
    finally:
        db_manager.dispose()


def test_duplicate_idempotent_requests_rollback_and_coupon_atomicity(tmp_path: Path) -> None:
    """Idempotent replay, failed-policy rollback, and single-use coupon enforcement."""
    db_manager, tenant_id, twin_id = _setup_twin(
        tmp_path,
        on_hand=3,
        policy_override=_baseline_policy(allow_stacking=True, allow_coupon_with_promo=True),
    )
    try:
        engine = TransactionEngine(session_factory=db_manager.session)

        # 1. Price/margin floor violation rolls back cleanly without deducting stock
        bad_promo = engine.execute(
            tenant_id=tenant_id,
            twin_id=twin_id,
            request=CommandRequest(
                command_name="checkout",
                actor_key="abuser",
                channel_type="online",
                location_code="NYC-01",
                parameters={"sku": "SHOE-LAST-1", "quantity": 1, "promotion_codes": ["DEEP95"]},
            ),
        )
        assert bad_promo.result_status == "rejected"
        assert bad_promo.error_code == "PROMOTION_POLICY_VIOLATION"
        assert bad_promo.state_before == bad_promo.state_after

        # 2. Checkout with single-use coupon and idempotency key
        first_checkout = engine.execute(
            tenant_id=tenant_id,
            twin_id=twin_id,
            request=CommandRequest(
                command_name="checkout",
                actor_key="buyer_1",
                channel_type="online",
                location_code="NYC-01",
                parameters={"sku": "SHOE-LAST-1", "quantity": 1, "coupon_code": "ONCE-ONLY"},
                idempotency_key="order-key-1",
            ),
        )
        assert first_checkout.result_status == "success"
        assert first_checkout.data["total"] == "80.00"
        order_id = first_checkout.data["order_id"]

        # 3. Duplicate checkout with identical idempotency key -> idempotent_replay, no double sell
        replay_checkout = engine.execute(
            tenant_id=tenant_id,
            twin_id=twin_id,
            request=CommandRequest(
                command_name="checkout",
                actor_key="buyer_1",
                channel_type="online",
                location_code="NYC-01",
                parameters={"sku": "SHOE-LAST-1", "quantity": 1, "coupon_code": "ONCE-ONLY"},
                idempotency_key="order-key-1",
            ),
        )
        assert replay_checkout.result_status == "idempotent_replay"

        # 4. Second buyer trying to reuse single-use coupon -> rejected & stock untouched
        reuse_attempt = engine.execute(
            tenant_id=tenant_id,
            twin_id=twin_id,
            request=CommandRequest(
                command_name="checkout",
                actor_key="buyer_2",
                channel_type="pos",
                location_code="NYC-01",
                parameters={"sku": "SHOE-LAST-1", "quantity": 1, "coupon_code": "ONCE-ONLY"},
                idempotency_key="order-key-2",
            ),
        )
        assert reuse_attempt.result_status == "rejected"
        assert reuse_attempt.error_code == "COUPON_SINGLE_USE_EXHAUSTED"

        # 5. Duplicate refund enforcement
        ref1 = engine.execute(
            tenant_id=tenant_id,
            twin_id=twin_id,
            request=CommandRequest(
                command_name="issue_refund",
                actor_key="buyer_1",
                channel_type="pos",
                location_code="NYC-01",
                parameters={"order_id": order_id, "amount": "40.00"},
                idempotency_key="refund-key-1",
            ),
        )
        assert ref1.result_status == "success"
        assert ref1.data["points_reversed"] == 40

        ref_replay = engine.execute(
            tenant_id=tenant_id,
            twin_id=twin_id,
            request=CommandRequest(
                command_name="issue_refund",
                actor_key="buyer_1",
                channel_type="pos",
                location_code="NYC-01",
                parameters={"order_id": order_id, "amount": "40.00"},
                idempotency_key="refund-key-1",
            ),
        )
        assert ref_replay.result_status == "idempotent_replay"

        check_db = db_manager.session()
        try:
            pos = check_db.scalar(
                select(TwinInventoryPosition).where(TwinInventoryPosition.twin_id == twin_id)
            )
            assert pos is not None
            assert pos.on_hand == 2  # Only buyer_1's 1 unit was sold
            refunds = list(
                check_db.scalars(select(TwinRefund).where(TwinRefund.twin_id == twin_id)).all()
            )
            assert len(refunds) == 1
        finally:
            check_db.close()
    finally:
        db_manager.dispose()


def test_reservation_release_reset_and_runner_reproducibility(tmp_path: Path) -> None:
    """Verify reservation/release, VirtualActorRunner race, reset, and identical state hash."""
    db_manager, tenant_id, twin_id = _setup_twin(tmp_path, on_hand=1)
    try:
        engine = TransactionEngine(session_factory=db_manager.session)

        # Reserve last unit, block rival, release, then verify available again
        res = engine.execute(
            tenant_id=tenant_id,
            twin_id=twin_id,
            request=CommandRequest(
                command_name="reserve_stock",
                actor_key="online_holder",
                channel_type="online",
                location_code="NYC-01",
                parameters={"sku": "SHOE-LAST-1", "quantity": 1},
            ),
        )
        assert res.result_status == "success"
        reservation_id = uuid.UUID(res.data["reservation_id"])

        blocked = engine.execute(
            tenant_id=tenant_id,
            twin_id=twin_id,
            request=CommandRequest(
                command_name="checkout",
                actor_key="pos_rival",
                channel_type="pos",
                location_code="NYC-01",
                parameters={"sku": "SHOE-LAST-1", "quantity": 1},
            ),
        )
        assert blocked.result_status == "rejected"
        assert blocked.error_code == "INSUFFICIENT_STOCK"

        released = engine.release_reservation(
            tenant_id=tenant_id, twin_id=twin_id, reservation_id=reservation_id
        )
        assert released["status"] == "released"

        # Reset back to baseline before deterministic scenario reproducibility runs
        mgr = DigitalTwinManager()
        db = db_manager.session()
        try:
            mgr.reset_workspace(db, tenant_id=tenant_id, twin_id=twin_id)
            db.commit()
        finally:
            db.close()

        scenario = ScenarioPayload.model_validate(
            {
                "name": "Deterministic Race",
                "category": "concurrent_inventory_race",
                "description": "Two deterministic sequential actors check out 1-unit SKU.",
                "required_data_domains": ["product_variants", "inventory", "prices"],
                "target_invariants": ["INV_SINGLE_UNIT_NO_OVERSELL"],
                "actor_journeys": [
                    {
                        "actor_key": "online_1",
                        "persona_category": "last_item_competitor",
                        "channel_type": "online",
                        "steps": [
                            {
                                "step_order": 1,
                                "command": "checkout",
                                "channel_type": "online",
                                "location_code": "NYC-01",
                                "parameters": {"sku": "SHOE-LAST-1", "quantity": 1},
                            }
                        ],
                    },
                    {
                        "actor_key": "pos_1",
                        "persona_category": "last_item_competitor",
                        "channel_type": "pos",
                        "steps": [
                            {
                                "step_order": 1,
                                "command": "checkout",
                                "channel_type": "pos",
                                "location_code": "NYC-01",
                                "parameters": {"sku": "SHOE-LAST-1", "quantity": 1},
                            }
                        ],
                    },
                ],
                "limits": {
                    "max_actors": 2,
                    "max_total_steps": 4,
                    "max_duration_seconds": 30,
                    "concurrent_execution": False,
                },
                "expected_outcome": "Exactly one actor wins the single unit.",
            }
        )

        runner = VirtualActorRunner(engine)
        run1 = runner.execute_scenario(
            tenant_id=tenant_id, twin_id=twin_id, scenario=scenario, seed=42
        )
        assert run1.succeeded_commands == 1
        assert run1.rejected_commands == 1

        # Reset and replay -> identical final_state_hash
        db = db_manager.session()
        try:
            mgr.reset_workspace(db, tenant_id=tenant_id, twin_id=twin_id)
            db.commit()
        finally:
            db.close()

        run2 = runner.execute_scenario(
            tenant_id=tenant_id, twin_id=twin_id, scenario=scenario, seed=42
        )
        assert run2.final_state_hash == run1.final_state_hash
    finally:
        db_manager.dispose()
