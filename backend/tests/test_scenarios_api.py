"""Integration tests for Scenario Engine API, 6-gate validation, and tenant isolation."""

import copy
import json
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from ai.providers.base import AIProvider, AIProviderError, AIProviderResponse
from ai.providers.deterministic_scenarios import CURATED_SCENARIO_TEMPLATES
from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.modules.scenarios.routes import get_scenario_ai_provider_override


class InvalidScenarioAIProvider(AIProvider):
    """Stub returning unsafe/prohibited scenario output."""

    @property
    def provider_name(self) -> str:
        return "stub_invalid"

    @property
    def model_name(self) -> str:
        return "stub-v1"

    def generate_structured(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2000
    ) -> AIProviderResponse:
        del system_prompt, user_prompt, max_tokens
        bad = copy.deepcopy(CURATED_SCENARIO_TEMPLATES["duplicate_refund"])
        bad["actor_journeys"][0]["steps"][0]["command"] = "production_write"
        return AIProviderResponse(
            raw_text=json.dumps({"scenarios": [bad]}),
            provider=self.provider_name,
            model_name=self.model_name,
        )


class FailingScenarioAIProvider(AIProvider):
    """Stub simulating an AI provider error/timeout."""

    @property
    def provider_name(self) -> str:
        return "stub_failing"

    @property
    def model_name(self) -> str:
        return "stub-v1"

    def generate_structured(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2000
    ) -> AIProviderResponse:
        del system_prompt, user_prompt, max_tokens
        raise AIProviderError("Simulated scenario AI provider outage")


@pytest.fixture
def phase6_app_and_client(tmp_path: Path) -> Generator[tuple[Any, TestClient], None, None]:
    """FastAPI app and TestClient backed by freshly migrated SQLite DB (0001..0006)."""
    db_file = tmp_path / "phase6_test.db"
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
        yield app, client


def _register(client: TestClient, email: str, tenant_name: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Scenario Owner",
            "password": "StrongPassword123!",
            "tenant_name": tenant_name,
        },
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _create_empty_snapshot(client: TestClient, headers: dict[str, str]) -> str:
    conn = client.post(
        "/api/v1/integrations",
        headers=headers,
        json={
            "name": "Catalog CSV",
            "source_type": "csv_file",
            "canonical_domain": "product_variants",
        },
    )
    assert conn.status_code == 201, conn.text
    conn_id = conn.json()["id"]

    up = client.post(
        f"/api/v1/integrations/{conn_id}/upload",
        headers=headers,
        files={
            "file": (
                "variants.csv",
                b"var_id,prod_id,sku_code,variant_title\nV1,P1,SKU-1,Sneaker\n",
                "text/csv",
            )
        },
    )
    assert up.status_code == 201, up.text
    sync_run_id = up.json()["sync_run_id"]

    mp = client.put(
        f"/api/v1/integrations/{conn_id}/mappings",
        headers=headers,
        json={
            "mapping_rules": {
                "source_variant_id": "var_id",
                "source_product_id": "prod_id",
                "sku": "sku_code",
                "title": "variant_title",
            }
        },
    )
    assert mp.status_code == 200, mp.text

    imp = client.post(
        f"/api/v1/integrations/{conn_id}/imports",
        headers=headers,
        json={"sync_run_id": sync_run_id},
    )
    assert imp.status_code == 200, imp.text

    snap = client.post(
        "/api/v1/snapshots",
        headers=headers,
        json={"name": "Variants Only Snapshot"},
    )
    assert snap.status_code == 201, snap.text
    return str(snap.json()["id"])


def test_templates_generation_reproducibility_versioning_and_toggle(
    phase6_app_and_client: tuple[Any, TestClient],
) -> None:
    _, client = phase6_app_and_client
    headers = _register(client, "owner@scenarios.example", "Scenario Retail")

    # 1. List all 7 curated templates
    tpl_res = client.get("/api/v1/scenarios/templates", headers=headers)
    assert tpl_res.status_code == 200
    templates = tpl_res.json()
    assert len(templates) == 7

    # 2. Create from template
    first_tpl = templates[0]["template"]
    create_res = client.post(
        "/api/v1/scenarios",
        headers=headers,
        json={"scenario": first_tpl, "source_type": "template", "is_enabled": True},
    )
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    scenario_id = created["id"]
    assert created["active_version"]["status"] == "validated"
    assert created["active_version"]["version_number"] == 1
    assert len(created["active_version"]["validation_report"]["gates"]) == 6

    # 3. Deterministic preview reproducibility
    gen_payload = {
        "categories": ["concurrent_inventory_race", "duplicate_refund"],
        "count": 2,
        "mode": "deterministic_fixture",
        "seed": 99,
        "save_to_library": False,
    }
    p1 = client.post("/api/v1/scenarios/generate", headers=headers, json=gen_payload)
    p2 = client.post("/api/v1/scenarios/generate", headers=headers, json=gen_payload)
    assert p1.status_code == 200
    assert p2.status_code == 200
    assert p1.json()["generated_scenarios"] == p2.json()["generated_scenarios"]
    assert p1.json()["saved_to_library"] is False
    assert p1.json()["saved_records"] == []

    # 4. Generate & persist batch
    gen_save = client.post(
        "/api/v1/scenarios/generate",
        headers=headers,
        json={**gen_payload, "save_to_library": True},
    )
    assert gen_save.status_code == 200
    assert len(gen_save.json()["saved_records"]) == 2

    # 5. Versioned edit creates v2 while preserving v1
    edited_payload = copy.deepcopy(first_tpl)
    edited_payload["limits"]["max_duration_seconds"] = 120
    upd_res = client.put(
        f"/api/v1/scenarios/{scenario_id}",
        headers=headers,
        json={"scenario": edited_payload},
    )
    assert upd_res.status_code == 200, upd_res.text
    detail = upd_res.json()
    assert detail["active_version"]["version_number"] == 2
    assert len(detail["versions"]) == 2

    # 6. Enable/disable toggle + validated_only & enabled_only filters
    tog = client.patch(
        f"/api/v1/scenarios/{scenario_id}/enabled",
        headers=headers,
        json={"is_enabled": False},
    )
    assert tog.status_code == 200
    assert tog.json()["is_enabled"] is False

    enabled_list = client.get(
        "/api/v1/scenarios?enabled_only=true&validated_only=true", headers=headers
    )
    assert enabled_list.status_code == 200
    assert all(item["id"] != scenario_id for item in enabled_list.json())


def test_validation_rejects_missing_snapshot_data_and_draft_config(
    phase6_app_and_client: tuple[Any, TestClient],
) -> None:
    _, client = phase6_app_and_client
    headers = _register(client, "qa@gates.example", "Gate Retail")

    snapshot_id = _create_empty_snapshot(client, headers)

    # Create scenario without snapshot first
    tpl = copy.deepcopy(CURATED_SCENARIO_TEMPLATES["coupon_reuse_limit"])
    create_res = client.post(
        "/api/v1/scenarios",
        headers=headers,
        json={"scenario": tpl, "source_type": "template"},
    )
    assert create_res.status_code == 201
    scenario_id = create_res.json()["id"]

    # Validate against snapshot lacking product_variants/inventory/prices/coupons -> rejected
    val_res = client.post(
        f"/api/v1/scenarios/{scenario_id}/validate",
        headers=headers,
        json={"snapshot_id": snapshot_id, "require_snapshot_data": True},
    )
    assert val_res.status_code == 200, val_res.text
    ver = val_res.json()
    assert ver["status"] == "rejected"
    assert ver["validation_report"]["passed"] is False
    gates = {g["gate"]: g for g in ver["validation_report"]["gates"]}
    assert gates["required_data_validation"]["passed"] is False

    # Draft business config ID fails at Gate 2 when creating with missing draft config
    draft_cfg = client.post(
        "/api/v1/business-configurations",
        headers=headers,
        json={
            "name": "Draft Policy",
            "change_reason": "Testing draft check",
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
                    "max_item_discount_pct": "30.00",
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
                    "loyalty_enabled": False,
                    "earn_points_per_currency_unit": None,
                    "point_redemption_value": None,
                    "allow_loyalty_with_coupons": False,
                    "reverse_points_on_return": "none",
                },
                "overrides": {"channel_overrides": [], "location_overrides": []},
            },
        },
    )
    assert draft_cfg.status_code == 201, draft_cfg.text
    draft_cfg_id = draft_cfg.json()["versions"][0]["id"]

    draft_val = client.post(
        f"/api/v1/scenarios/{scenario_id}/validate",
        headers=headers,
        json={"business_configuration_version_id": draft_cfg_id, "require_snapshot_data": False},
    )
    assert draft_val.status_code == 200
    assert draft_val.json()["status"] == "rejected"
    assert {g["gate"]: g for g in draft_val.json()["validation_report"]["gates"]}[
        "business_policy_validation"
    ]["passed"] is False


def test_ai_invalid_output_provider_failure_and_tenant_isolation(
    phase6_app_and_client: tuple[Any, TestClient],
) -> None:
    app, client = phase6_app_and_client
    headers_a = _register(client, "a@sc-iso.example", "Tenant A")
    headers_b = _register(client, "b@sc-iso.example", "Tenant B")

    # 1. Invalid AI provider output -> 422 INVALID_AI_OUTPUT, nothing saved
    app.dependency_overrides[get_scenario_ai_provider_override] = lambda: (
        InvalidScenarioAIProvider()
    )
    try:
        bad_res = client.post(
            "/api/v1/scenarios/generate",
            headers=headers_a,
            json={
                "categories": ["duplicate_refund"],
                "count": 1,
                "mode": "ai_claude",
                "save_to_library": True,
            },
        )
        assert bad_res.status_code == 422
        assert bad_res.json()["error"]["code"] == "INVALID_AI_OUTPUT"
    finally:
        app.dependency_overrides.pop(get_scenario_ai_provider_override, None)

    assert client.get("/api/v1/scenarios", headers=headers_a).json() == []

    # 2. Failing AI provider -> 503 AI_PROVIDER_UNAVAILABLE
    app.dependency_overrides[get_scenario_ai_provider_override] = lambda: (
        FailingScenarioAIProvider()
    )
    try:
        fail_res = client.post(
            "/api/v1/scenarios/generate",
            headers=headers_a,
            json={
                "categories": ["duplicate_refund"],
                "count": 1,
                "mode": "ai_claude",
                "save_to_library": False,
            },
        )
        assert fail_res.status_code == 503
        assert fail_res.json()["error"]["code"] == "AI_PROVIDER_UNAVAILABLE"
    finally:
        app.dependency_overrides.pop(get_scenario_ai_provider_override, None)

    # 3. Tenant isolation
    created = client.post(
        "/api/v1/scenarios",
        headers=headers_a,
        json={"scenario": CURATED_SCENARIO_TEMPLATES["duplicate_refund"], "source_type": "manual"},
    )
    assert created.status_code == 201
    scenario_a_id = created.json()["id"]

    assert client.get("/api/v1/scenarios", headers=headers_b).json() == []
    assert client.get(f"/api/v1/scenarios/{scenario_a_id}", headers=headers_b).status_code == 404
    assert (
        client.patch(
            f"/api/v1/scenarios/{scenario_a_id}/enabled",
            headers=headers_b,
            json={"is_enabled": False},
        ).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/scenarios/{uuid.uuid4()}", headers=headers_a).status_code == 404
    )
