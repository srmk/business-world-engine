"""API tests for deterministic invariant auditing, findings, and tenant isolation."""

from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.tests.test_digital_twin_api import _register, _seed_snapshot_and_published_policy


@pytest.fixture
def phase8_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    """TestClient backed by freshly migrated SQLite DB (0001..0008)."""
    db_file = tmp_path / "phase8_test.db"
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


def test_invariant_audit_api_persistence_and_isolation(phase8_client: TestClient) -> None:
    headers_a = _register(phase8_client, "audit_a@retail.example", "Audit Retail A")
    headers_b = _register(phase8_client, "audit_b@retail.example", "Audit Retail B")

    snapshot_id, cfg_ver_id = _seed_snapshot_and_published_policy(phase8_client, headers_a)

    twin = phase8_client.post(
        "/api/v1/digital-twins",
        headers=headers_a,
        json={
            "name": "Audited Twin",
            "snapshot_id": snapshot_id,
            "business_configuration_version_id": cfg_ver_id,
            "seed": 42,
        },
    ).json()
    twin_id = twin["id"]

    chk = phase8_client.post(
        f"/api/v1/digital-twins/{twin_id}/commands",
        headers=headers_a,
        json={
            "command_name": "checkout",
            "actor_key": "shopper_a",
            "channel_type": "online",
            "location_code": "NYC-01",
            "parameters": {"sku": "SKU-RACE-1", "quantity": 1},
            "idempotency_key": "audit-chk-1",
        },
    )
    assert chk.status_code == 200
    assert chk.json()["result_status"] == "success"

    audit_res = phase8_client.post(
        f"/api/v1/digital-twins/{twin_id}/audit", headers=headers_a
    )
    assert audit_res.status_code == 200, audit_res.text
    detail = audit_res.json()
    assert detail["overall_status"] == "PASS"
    assert detail["total_invariants"] == 17
    assert detail["failed_count"] == 0
    assert len(detail["invariant_results"]) == 17

    list_res = phase8_client.get(f"/api/v1/digital-twins/{twin_id}/audits", headers=headers_a)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1
    audit_id = list_res.json()[0]["id"]

    get_res = phase8_client.get(
        f"/api/v1/digital-twins/{twin_id}/audits/{audit_id}", headers=headers_a
    )
    assert get_res.status_code == 200
    assert get_res.json()["id"] == audit_id

    # Cross-tenant isolation
    assert (
        phase8_client.post(
            f"/api/v1/digital-twins/{twin_id}/audit", headers=headers_b
        ).status_code
        == 404
    )
    assert (
        phase8_client.get(
            f"/api/v1/digital-twins/{twin_id}/audits", headers=headers_b
        ).status_code
        == 404
    )
    assert (
        phase8_client.get(
            f"/api/v1/digital-twins/{twin_id}/audits/{audit_id}", headers=headers_b
        ).status_code
        == 404
    )
