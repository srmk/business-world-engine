"""Tests for Phase 4 business configurations, immutability, diffing, and campaigns."""

import copy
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
def phase4_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    """TestClient backed by freshly migrated SQLite DB (0001..0004)."""
    db_file = tmp_path / "phase4_test.db"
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
            "full_name": "Policy Admin",
            "password": "StrongPassword123!",
            "tenant_name": tenant_name,
        },
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _valid_policy() -> dict[str, Any]:
    return {
        "pricing_cost": {
            "minimum_selling_price": "5.00",
            "require_cost_basis_for_margin": True,
            "allow_sale_below_cost": False,
            "max_price_change_pct": "50.00",
        },
        "margin_thresholds": {
            "minimum_net_margin_pct": "12.00",
            "warning_margin_pct": "18.00",
        },
        "discount_limits": {
            "max_item_discount_pct": "35.00",
            "max_order_discount_pct": "40.00",
            "max_order_discount_amount": "250.00",
        },
        "promotion_compatibility": {
            "allow_promotion_stacking": False,
            "incompatible_promotion_pairs": [["SPRING20", "VIP10"]],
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
            "default_safety_stock": 1,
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
        "overrides": {
            "channel_overrides": [
                {
                    "channel_code": "pos",
                    "minimum_selling_price": "5.00",
                    "minimum_net_margin_pct": "10.00",
                    "max_order_discount_pct": None,
                    "allow_promotion_stacking": None,
                    "max_coupons_per_order": 1,
                    "safety_stock_buffer": 0,
                }
            ],
            "location_overrides": [
                {
                    "location_code": "nyc-01",
                    "safety_stock_buffer": 2,
                    "reservation_ttl_seconds": 600,
                    "allow_negative_available_to_sell": False,
                }
            ],
        },
    }


def test_policy_validation_rejects_inconsistent_rules(phase4_client: TestClient) -> None:
    headers = _register(phase4_client, "val@retail.example", "Validator Corp")

    # 1. warning_margin_pct < minimum_net_margin_pct
    bad_margin = _valid_policy()
    bad_margin["margin_thresholds"]["minimum_net_margin_pct"] = "25.00"
    bad_margin["margin_thresholds"]["warning_margin_pct"] = "15.00"
    res1 = phase4_client.post(
        "/api/v1/business-configurations",
        headers=headers,
        json={
            "name": "Bad Margin",
            "change_reason": "Test invalid margin",
            "policy_payload": bad_margin,
        },
    )
    assert res1.status_code == 422

    # 2. loyalty_enabled=True without rates
    bad_loyalty = _valid_policy()
    bad_loyalty["loyalty_rules"]["point_redemption_value"] = None
    res2 = phase4_client.post(
        "/api/v1/business-configurations",
        headers=headers,
        json={
            "name": "Bad Loyalty",
            "change_reason": "Test invalid loyalty",
            "policy_payload": bad_loyalty,
        },
    )
    assert res2.status_code == 422

    # 3. Self-incompatible promotion pair
    bad_promo = _valid_policy()
    bad_promo["promotion_compatibility"]["incompatible_promotion_pairs"] = [["VIP10", "vip10"]]
    res3 = phase4_client.post(
        "/api/v1/business-configurations",
        headers=headers,
        json={
            "name": "Bad Promo",
            "change_reason": "Test invalid promo pair",
            "policy_payload": bad_promo,
        },
    )
    assert res3.status_code == 422

    # 4. Duplicate channel override code
    bad_override = _valid_policy()
    bad_override["overrides"]["channel_overrides"].append(
        {"channel_code": "POS", "safety_stock_buffer": 5}
    )
    res4 = phase4_client.post(
        "/api/v1/business-configurations",
        headers=headers,
        json={
            "name": "Bad Override",
            "change_reason": "Test duplicate channel override",
            "policy_payload": bad_override,
        },
    )
    assert res4.status_code == 422


def test_version_immutability_publishing_and_comparison(phase4_client: TestClient) -> None:
    headers = _register(phase4_client, "cfg@retail.example", "Versioned Retail")
    policy_v1 = _valid_policy()

    created = phase4_client.post(
        "/api/v1/business-configurations",
        headers=headers,
        json={
            "name": "Omnichannel Baseline",
            "description": "Core Q4 policy",
            "change_reason": "Initial baseline draft",
            "policy_payload": policy_v1,
        },
    )
    assert created.status_code == 201, created.text
    config_id = created.json()["id"]
    v1 = created.json()["versions"][0]
    v1_id = v1["id"]
    assert v1["status"] == "draft"
    assert v1["version_number"] == 1

    # Draft can be edited
    policy_v1_edit = copy.deepcopy(policy_v1)
    policy_v1_edit["margin_thresholds"]["minimum_net_margin_pct"] = "14.00"
    edited = phase4_client.put(
        f"/api/v1/business-configurations/{config_id}/versions/{v1_id}",
        headers=headers,
        json={
            "change_reason": "Raise margin floor to 14%",
            "policy_payload": policy_v1_edit,
        },
    )
    assert edited.status_code == 200
    v1_hash = edited.json()["content_hash"]

    # Publish v1
    published = phase4_client.post(
        f"/api/v1/business-configurations/{config_id}/versions/{v1_id}/publish",
        headers=headers,
        json={"change_reason": "Approved for Q4 launch"},
    )
    assert published.status_code == 200
    assert published.json()["status"] == "published"
    assert published.json()["published_at"] is not None

    # Published v1 is strictly immutable
    immutable_attempt = phase4_client.put(
        f"/api/v1/business-configurations/{config_id}/versions/{v1_id}",
        headers=headers,
        json={
            "change_reason": "Illegal post-publish edit",
            "policy_payload": policy_v1,
        },
    )
    assert immutable_attempt.status_code == 409

    # Clone v1 -> v2 draft and modify concurrency & discount policies
    v2_draft = phase4_client.post(
        f"/api/v1/business-configurations/{config_id}/versions",
        headers=headers,
        json={
            "change_reason": "Create v2 for Black Friday promo rules",
            "source_version_id": v1_id,
        },
    )
    assert v2_draft.status_code == 201
    v2_id = v2_draft.json()["id"]
    assert v2_draft.json()["version_number"] == 2
    assert v2_draft.json()["status"] == "draft"

    policy_v2 = copy.deepcopy(policy_v1_edit)
    policy_v2["discount_limits"]["max_order_discount_pct"] = "50.00"
    policy_v2["inventory_policy"]["concurrency_control_mode"] = "unprotected_demo"
    phase4_client.put(
        f"/api/v1/business-configurations/{config_id}/versions/{v2_id}",
        headers=headers,
        json={
            "change_reason": "Test Black Friday 50% cap and unprotected race scenario",
            "policy_payload": policy_v2,
        },
    )

    # Publish v2 -> v1 becomes superseded (still immutable & preserved)
    pub_v2 = phase4_client.post(
        f"/api/v1/business-configurations/{config_id}/publish",
        headers=headers,
        json={"version_id": v2_id},
    )
    assert pub_v2.status_code == 200
    assert pub_v2.json()["status"] == "published"

    detail = phase4_client.get(
        f"/api/v1/business-configurations/{config_id}", headers=headers
    ).json()
    versions_by_num = {v["version_number"]: v for v in detail["versions"]}
    assert versions_by_num[1]["status"] == "superseded"
    assert versions_by_num[1]["content_hash"] == v1_hash
    assert versions_by_num[2]["status"] == "published"

    # Compare v1 vs v2
    diff_res = phase4_client.get(
        f"/api/v1/business-configurations/{config_id}/compare?from_version=1&to_version=2",
        headers=headers,
    )
    assert diff_res.status_code == 200
    diff_data = diff_res.json()
    assert diff_data["difference_count"] == 2
    paths = {d["path"] for d in diff_data["differences"]}
    assert paths == {
        "discount_limits.max_order_discount_pct",
        "inventory_policy.concurrency_control_mode",
    }

    # Audit log records configuration changes and reasons
    audits = phase4_client.get("/api/v1/audit-logs", headers=headers).json()
    actions = {a["action"] for a in audits}
    expected_actions = {
        "configuration.created",
        "configuration.published",
        "configuration.version_created",
    }
    assert expected_actions.issubset(actions)


def test_campaign_requires_published_config_and_enforces_tenant_isolation(
    phase4_client: TestClient,
) -> None:
    a_headers = _register(phase4_client, "a@cfg.example", "Tenant A")
    b_headers = _register(phase4_client, "b@cfg.example", "Tenant B")

    cfg = phase4_client.post(
        "/api/v1/business-configurations",
        headers=a_headers,
        json={
            "name": "Tenant A Policy",
            "change_reason": "Draft v1",
            "policy_payload": _valid_policy(),
        },
    ).json()
    cfg_id = cfg["id"]
    draft_ver_id = cfg["versions"][0]["id"]

    # Campaign cannot bind to an unpublished draft configuration version
    draft_bind = phase4_client.post(
        "/api/v1/campaigns",
        headers=a_headers,
        json={
            "name": "Holiday Sale",
            "business_configuration_version_id": draft_ver_id,
            "target_channel_codes": ["web"],
            "target_location_codes": ["nyc-01"],
            "promotion_codes": ["spring20"],
            "coupon_codes": ["save10"],
            "change_reason": "Attempt draft binding",
        },
    )
    assert draft_bind.status_code == 409

    # Publish config version, then bind & publish campaign
    phase4_client.post(
        f"/api/v1/business-configurations/{cfg_id}/versions/{draft_ver_id}/publish",
        headers=a_headers,
    )
    camp = phase4_client.post(
        "/api/v1/campaigns",
        headers=a_headers,
        json={
            "name": "Holiday Sale",
            "business_configuration_version_id": draft_ver_id,
            "target_channel_codes": ["web", "pos"],
            "target_location_codes": ["nyc-01"],
            "promotion_codes": ["spring20"],
            "coupon_codes": ["save10"],
            "change_reason": "Bind to published config v1",
        },
    )
    assert camp.status_code == 201
    camp_id = camp.json()["id"]
    camp_ver_id = camp.json()["versions"][0]["id"]
    assert camp.json()["versions"][0]["target_channel_codes"] == ["WEB", "POS"]

    pub_camp = phase4_client.post(
        f"/api/v1/campaigns/{camp_id}/versions/{camp_ver_id}/publish",
        headers=a_headers,
    )
    assert pub_camp.status_code == 200
    assert pub_camp.json()["status"] == "published"

    # Published campaign version is immutable
    immutable_camp = phase4_client.put(
        f"/api/v1/campaigns/{camp_id}/versions/{camp_ver_id}",
        headers=a_headers,
        json={
            "business_configuration_version_id": draft_ver_id,
            "change_reason": "Illegal edit",
        },
    )
    assert immutable_camp.status_code == 409

    # Cross-tenant isolation: Tenant B cannot access Tenant A's configs or campaigns
    assert phase4_client.get("/api/v1/business-configurations", headers=b_headers).json() == []
    assert (
        phase4_client.get(
            f"/api/v1/business-configurations/{cfg_id}", headers=b_headers
        ).status_code
        == 404
    )
    assert (
        phase4_client.post(
            "/api/v1/campaigns",
            headers=b_headers,
            json={
                "name": "Cross Tenant Hijack",
                "business_configuration_version_id": draft_ver_id,
                "change_reason": "Attempt cross-tenant config bind",
            },
        ).status_code
        == 404
    )
