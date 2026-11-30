"""API tests for Digital Twin hydration, concurrent scenario runs, reset, and isolation."""

import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app


@pytest.fixture
def phase7_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    """TestClient backed by freshly migrated SQLite DB (0001..0007)."""
    db_file = tmp_path / "phase7_test.db"
    db_url = f"sqlite+pysqlite:///{db_file}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    settings = Settings(
        app_env="test",
        debug=False,
        log_level="INFO",
        log_json=True,
        database_url=db_url,
        redis_url="redis://localhost:6379/15",
        object_storage_dir=str(tmp_path / "storage"),
        cors_origins=["http://localhost:5173"],
        jwt_secret_key="test-jwt-secret-key-at-least-32-characters-long",
    )
    app = create_app(settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def _register(client: TestClient, email: str, tenant_name: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Twin Operator",
            "password": "StrongPassword123!",
            "tenant_name": tenant_name,
        },
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _import_csv(
    client: TestClient,
    headers: dict[str, str],
    name: str,
    domain: str,
    csv_bytes: bytes,
    mapping: dict[str, str],
) -> None:
    conn = client.post(
        "/api/v1/integrations",
        headers=headers,
        json={"name": name, "source_type": "csv_file", "canonical_domain": domain},
    )
    assert conn.status_code == 201, conn.text
    conn_id = conn.json()["id"]

    up = client.post(
        f"/api/v1/integrations/{conn_id}/upload",
        headers=headers,
        files={"file": (f"{domain}.csv", csv_bytes, "text/csv")},
    )
    assert up.status_code == 201, up.text
    sync_run_id = up.json()["sync_run_id"]

    mp = client.put(
        f"/api/v1/integrations/{conn_id}/mappings",
        headers=headers,
        json={"mapping_rules": mapping},
    )
    assert mp.status_code == 200, mp.text

    imp = client.post(
        f"/api/v1/integrations/{conn_id}/imports",
        headers=headers,
        json={"sync_run_id": sync_run_id},
    )
    assert imp.status_code == 200, imp.text


def _seed_snapshot_and_published_policy(
    client: TestClient, headers: dict[str, str]
) -> tuple[str, str]:
    _import_csv(
        client,
        headers,
        "Variants",
        "product_variants",
        b"vid,pid,sku,title\nV1,P1,SKU-RACE-1,Limited Sneaker\n",
        {"source_variant_id": "vid", "source_product_id": "pid", "sku": "sku", "title": "title"},
    )
    _import_csv(
        client,
        headers,
        "Inventory",
        "inventory",
        b"rid,sku,loc,qty,ts\nINV1,SKU-RACE-1,NYC-01,1,2026-11-30T10:00:00Z\n",
        {
            "source_record_id": "rid",
            "sku": "sku",
            "location_code": "loc",
            "on_hand": "qty",
            "source_updated_at": "ts",
        },
    )
    _import_csv(
        client,
        headers,
        "Prices",
        "prices",
        (
            b"rid,sku,ch,curr,lp,sp,cb,ts\n"
            b"PR1,SKU-RACE-1,ONLINE,USD,100.00,100.00,50.00,2026-11-30T10:00:00Z\n"
            b"PR2,SKU-RACE-1,POS,USD,100.00,100.00,50.00,2026-11-30T10:00:00Z\n"
        ),
        {
            "source_record_id": "rid",
            "sku": "sku",
            "channel_code": "ch",
            "currency": "curr",
            "list_price": "lp",
            "sale_price": "sp",
            "cost_basis": "cb",
            "source_updated_at": "ts",
        },
    )
    snap = client.post("/api/v1/snapshots", headers=headers, json={"name": "Race Snapshot"})
    assert snap.status_code == 201, snap.text
    snapshot_id = str(snap.json()["id"])

    cfg_res = client.post(
        "/api/v1/business-configurations",
        headers=headers,
        json={
            "name": "Launch Policy",
            "change_reason": "Initial policy",
            "policy_payload": {
                "pricing_cost": {
                    "minimum_selling_price": "5.00",
                    "require_cost_basis_for_margin": True,
                    "allow_sale_below_cost": False,
                    "max_price_change_pct": "50.00",
                },
                "margin_thresholds": {
                    "minimum_net_margin_pct": "10.00",
                    "warning_margin_pct": "15.00",
                },
                "discount_limits": {
                    "max_item_discount_pct": "35.00",
                    "max_order_discount_pct": "40.00",
                    "max_order_discount_amount": "200.00",
                },
                "promotion_compatibility": {
                    "allow_promotion_stacking": False,
                    "incompatible_promotion_pairs": [],
                    "stacking_priority_mode": "highest_priority_first",
                },
                "coupon_rules": {
                    "max_coupons_per_order": 1,
                    "allow_coupon_with_promotion": False,
                    "enforce_single_use_atomicity": True,
                    "enforce_validity_window": True,
                },
                "inventory_policy": {
                    "availability_formula": "on_hand_minus_reserved_allocated_safety",
                    "allow_negative_available_to_sell": False,
                    "reservation_ttl_seconds": 900,
                    "concurrency_control_mode": "atomic_row_lock",
                    "default_safety_stock": 0,
                },
                "order_checkout": {
                    "max_quantity_per_sku": 10,
                    "max_order_total": "2500.00",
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
                    "loyalty_enabled": True,
                    "earn_points_per_currency_unit": "1.00",
                    "point_redemption_value": "0.01",
                    "allow_loyalty_with_coupons": True,
                    "reverse_points_on_return": "proportional",
                },
                "overrides": {"channel_overrides": [], "location_overrides": []},
            },
        },
    )
    assert cfg_res.status_code == 201, cfg_res.text
    cfg_id = cfg_res.json()["id"]
    ver_id = str(cfg_res.json()["versions"][0]["id"])
    pub = client.post(
        f"/api/v1/business-configurations/{cfg_id}/versions/{ver_id}/publish",
        headers=headers,
        json={"change_reason": "Approve for twin"},
    )
    assert pub.status_code == 200, pub.text
    return snapshot_id, ver_id


def test_digital_twin_lifecycle_concurrent_scenario_reset_and_isolation(
    phase7_client: TestClient,
) -> None:
    headers_a = _register(phase7_client, "a@twin.example", "Twin Retail A")
    headers_b = _register(phase7_client, "b@twin.example", "Twin Retail B")

    snapshot_id, cfg_ver_id = _seed_snapshot_and_published_policy(phase7_client, headers_a)

    # 1. Create Digital Twin
    create_twin = phase7_client.post(
        "/api/v1/digital-twins",
        headers=headers_a,
        json={
            "name": "Q4 Launch Twin",
            "snapshot_id": snapshot_id,
            "business_configuration_version_id": cfg_ver_id,
            "seed": 42,
        },
    )
    assert create_twin.status_code == 201, create_twin.text
    twin = create_twin.json()
    twin_id = twin["id"]
    baseline_state_hash = twin["current_state_hash"]

    # 2. Execute single command (view_product) + return/checkout + reset
    view_res = phase7_client.post(
        f"/api/v1/digital-twins/{twin_id}/commands",
        headers=headers_a,
        json={
            "command_name": "view_product",
            "actor_key": "inspector_1",
            "channel_type": "online",
            "location_code": "NYC-01",
            "parameters": {"sku": "SKU-RACE-1"},
        },
    )
    assert view_res.status_code == 200, view_res.text
    assert view_res.json()["data"]["available_to_sell"] == 1

    # 3. Create concurrent inventory race scenario and execute via API
    sc_res = phase7_client.post(
        "/api/v1/scenarios",
        headers=headers_a,
        json={
            "scenario": {
                "name": "Last Unit Online vs POS Race",
                "category": "concurrent_inventory_race",
                "description": "Concurrent online and POS checkout on 1-unit SKU.",
                "required_data_domains": ["product_variants", "inventory", "prices"],
                "target_invariants": ["INV_SINGLE_UNIT_NO_OVERSELL", "INV_STOCK_NON_NEGATIVE"],
                "actor_journeys": [
                    {
                        "actor_key": "online_buyer",
                        "persona_category": "last_item_competitor",
                        "channel_type": "online",
                        "concurrency_group": "last_unit",
                        "steps": [
                            {
                                "step_order": 1,
                                "command": "checkout",
                                "channel_type": "online",
                                "location_code": "NYC-01",
                                "parameters": {"sku": "SKU-RACE-1", "quantity": 1},
                            }
                        ],
                    },
                    {
                        "actor_key": "pos_buyer",
                        "persona_category": "last_item_competitor",
                        "channel_type": "pos",
                        "concurrency_group": "last_unit",
                        "steps": [
                            {
                                "step_order": 1,
                                "command": "checkout",
                                "channel_type": "pos",
                                "location_code": "NYC-01",
                                "parameters": {"sku": "SKU-RACE-1", "quantity": 1},
                            }
                        ],
                    },
                ],
                "limits": {
                    "max_actors": 2,
                    "max_total_steps": 4,
                    "max_duration_seconds": 30,
                    "concurrent_execution": True,
                },
                "expected_outcome": "At most one shopper purchases the single unit.",
            },
            "source_type": "manual",
            "business_configuration_version_id": cfg_ver_id,
            "snapshot_id": snapshot_id,
        },
    )
    assert sc_res.status_code == 201, sc_res.text
    scenario_id = sc_res.json()["id"]

    exec_res = phase7_client.post(
        f"/api/v1/digital-twins/{twin_id}/execute-scenario",
        headers=headers_a,
        json={"scenario_id": scenario_id, "reset_before_run": True},
    )
    assert exec_res.status_code == 200, exec_res.text
    summary: dict[str, Any] = exec_res.json()
    assert summary["concurrent_mode"] is True
    assert summary["succeeded_commands"] == 1
    assert summary["rejected_commands"] == 1

    inv_res = phase7_client.get(f"/api/v1/digital-twins/{twin_id}/inventory", headers=headers_a)
    assert inv_res.status_code == 200
    assert inv_res.json()[0]["on_hand"] == 0

    orders_res = phase7_client.get(f"/api/v1/digital-twins/{twin_id}/orders", headers=headers_a)
    assert orders_res.status_code == 200
    assert len(orders_res.json()) == 1

    traces_res = phase7_client.get(f"/api/v1/digital-twins/{twin_id}/traces", headers=headers_a)
    assert traces_res.status_code == 200
    assert len(traces_res.json()) == 2

    # 4. Reset restores baseline hash, 0 orders, 0 traces, on_hand = 1
    reset_res = phase7_client.post(f"/api/v1/digital-twins/{twin_id}/reset", headers=headers_a)
    assert reset_res.status_code == 200
    assert reset_res.json()["current_state_hash"] == baseline_state_hash
    inv_after = phase7_client.get(
        f"/api/v1/digital-twins/{twin_id}/inventory", headers=headers_a
    )
    assert inv_after.json()[0]["on_hand"] == 1
    ord_after = phase7_client.get(f"/api/v1/digital-twins/{twin_id}/orders", headers=headers_a)
    assert ord_after.json() == []

    # 5. Cross-tenant isolation
    assert phase7_client.get("/api/v1/digital-twins", headers=headers_b).json() == []
    assert (
        phase7_client.get(f"/api/v1/digital-twins/{twin_id}", headers=headers_b).status_code == 404
    )
    assert (
        phase7_client.post(f"/api/v1/digital-twins/{twin_id}/reset", headers=headers_b).status_code
        == 404
    )
    assert (
        phase7_client.get(f"/api/v1/digital-twins/{uuid.uuid4()}", headers=headers_a).status_code
        == 404
    )
