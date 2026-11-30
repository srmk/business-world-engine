"""Integration tests for Integration Center, Canonical Data, Snapshots, and Tenant Isolation."""

import io
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from openpyxl import Workbook

from backend.app.core.config import Settings
from backend.app.main import create_app


@pytest.fixture
def phase3_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    """TestClient backed by freshly migrated SQLite DB and isolated storage root."""
    db_file = tmp_path / "phase3_test.db"
    db_url = f"sqlite+pysqlite:///{db_file}"
    storage_dir = tmp_path / "storage"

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
        object_storage_dir=str(storage_dir),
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
            "full_name": "Test Admin",
            "password": "StrongPassword123!",
            "tenant_name": tenant_name,
        },
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _import_dataset(
    client: TestClient,
    headers: dict[str, str],
    name: str,
    source_type: str,
    domain: str,
    filename: str,
    file_bytes: bytes,
    mapping_rules: dict[str, str],
) -> dict[str, Any]:
    conn_res = client.post(
        "/api/v1/integrations",
        headers=headers,
        json={"name": name, "source_type": source_type, "canonical_domain": domain},
    )
    assert conn_res.status_code == 201, conn_res.text
    conn_id = conn_res.json()["id"]

    up_res = client.post(
        f"/api/v1/integrations/{conn_id}/upload",
        headers=headers,
        files={"file": (filename, file_bytes, "application/octet-stream")},
    )
    assert up_res.status_code == 201, up_res.text
    sync_run_id = up_res.json()["sync_run_id"]

    map_res = client.put(
        f"/api/v1/integrations/{conn_id}/mappings",
        headers=headers,
        json={"mapping_rules": mapping_rules},
    )
    assert map_res.status_code == 200, map_res.text

    exec_res = client.post(
        f"/api/v1/integrations/{conn_id}/imports",
        headers=headers,
        json={"sync_run_id": sync_run_id},
    )
    assert exec_res.status_code == 200, exec_res.text
    result: dict[str, Any] = exec_res.json()
    return result


def test_source_secret_rejection_invalid_files_and_mapping_errors(
    phase3_client: TestClient,
) -> None:
    headers = _register(phase3_client, "admin@one.example", "Retailer One")

    # Reject inline secret keys in config_metadata
    bad_conn = phase3_client.post(
        "/api/v1/integrations",
        headers=headers,
        json={
            "name": "Insecure Source",
            "source_type": "rest_api",
            "canonical_domain": "products",
            "config_metadata": {"api_key": "plaintext-secret"},
        },
    )
    assert bad_conn.status_code == 422

    # Unconfigured vendor connector returns unconfigured health
    rest_conn = phase3_client.post(
        "/api/v1/integrations",
        headers=headers,
        json={
            "name": "Future POS",
            "source_type": "pos",
            "canonical_domain": "orders",
        },
    )
    assert rest_conn.status_code == 201
    test_res = phase3_client.post(
        f"/api/v1/integrations/{rest_conn.json()['id']}/test",
        headers=headers,
    )
    assert test_res.status_code == 200
    assert test_res.json()["ok"] is False
    assert test_res.json()["connection_health"] == "unconfigured"

    # CSV source setup
    csv_conn = phase3_client.post(
        "/api/v1/integrations",
        headers=headers,
        json={
            "name": "Catalog CSV",
            "source_type": "csv_file",
            "canonical_domain": "product_variants",
        },
    ).json()
    conn_id = csv_conn["id"]

    # Reject wrong extension or empty file
    bad_upload = phase3_client.post(
        f"/api/v1/integrations/{conn_id}/upload",
        headers=headers,
        files={"file": ("bad.txt", b"a,b\n1,2\n", "text/plain")},
    )
    assert bad_upload.status_code == 422

    # Upload CSV with 1 valid row, 1 missing-SKU row, and 1 duplicate-SKU row
    csv_payload = (
        b"var_id,prod_id,sku_code,variant_title\n"
        b"V1,P1,SKU-001,Blue Shoe M\n"
        b"V2,P1,,Missing SKU Row\n"
        b"V3,P1,SKU-001,Duplicate SKU Row\n"
    )
    upload = phase3_client.post(
        f"/api/v1/integrations/{conn_id}/upload",
        headers=headers,
        files={"file": ("variants.csv", csv_payload, "text/csv")},
    )
    assert upload.status_code == 201
    sync_run_id = upload.json()["sync_run_id"]

    # Cannot execute import before mapping is saved
    no_map_exec = phase3_client.post(
        f"/api/v1/integrations/{conn_id}/imports",
        headers=headers,
        json={"sync_run_id": sync_run_id},
    )
    assert no_map_exec.status_code == 409

    # Reject mapping missing required canonical fields
    incomplete_map = phase3_client.put(
        f"/api/v1/integrations/{conn_id}/mappings",
        headers=headers,
        json={"mapping_rules": {"sku": "sku_code"}},
    )
    assert incomplete_map.status_code == 422

    # Reject unknown canonical target fields
    unknown_map = phase3_client.put(
        f"/api/v1/integrations/{conn_id}/mappings",
        headers=headers,
        json={"mapping_rules": {"non_existent_field": "sku_code"}},
    )
    assert unknown_map.status_code == 422

    # Save valid mapping
    valid_map = phase3_client.put(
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
    assert valid_map.status_code == 200
    assert valid_map.json()["version"] == 1

    # Execute import: 1 accepted, 2 rejected (missing + duplicate)
    exec_res = phase3_client.post(
        f"/api/v1/integrations/{conn_id}/imports",
        headers=headers,
        json={"sync_run_id": sync_run_id},
    )
    assert exec_res.status_code == 200
    detail = exec_res.json()
    assert detail["status"] == "completed_with_errors"
    assert detail["accepted_rows"] == 1
    assert detail["rejected_rows"] == 2
    error_codes = {err["error_code"] for err in detail["errors"]}
    assert "MISSING_REQUIRED_FIELD" in error_codes
    assert "DUPLICATE_RECORD_IN_BATCH" in error_codes


def test_canonical_pipeline_temporal_warning_and_snapshot_reproducibility(
    phase3_client: TestClient,
) -> None:
    headers = _register(phase3_client, "ops@omni.example", "Omni Retailer")

    # 1. Import products via JSON
    _import_dataset(
        phase3_client,
        headers,
        name="Products JSON",
        source_type="json_file",
        domain="products",
        filename="products.json",
        file_bytes=(
            b'[{"id":"P-1","code":"SHOE","title":"Runner Pro","brand":"Omni","category":"Shoes"}]'
        ),
        mapping_rules={
            "source_product_id": "id",
            "sku_code": "code",
            "name": "title",
            "brand": "brand",
            "category": "category",
        },
    )

    # 2. Import product_variants via CSV
    _import_dataset(
        phase3_client,
        headers,
        name="Variants CSV",
        source_type="csv_file",
        domain="product_variants",
        filename="variants.csv",
        file_bytes=b"vid,pid,sku,title\nV-1,P-1,SHOE-BLK-10,Runner Pro Black 10\n",
        mapping_rules={
            "source_variant_id": "vid",
            "source_product_id": "pid",
            "sku": "sku",
            "title": "title",
        },
    )

    # 3. Import stale inventory via Excel (.xlsx) - 2026-11-25 (5 days older than prices!)
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["rec_id", "sku", "loc", "on_hand", "updated_at"])
    ws.append(["INV-1", "SHOE-BLK-10", "NYC-01", 1, "2026-11-25T10:00:00Z"])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    _import_dataset(
        phase3_client,
        headers,
        name="Inventory Excel",
        source_type="excel_file",
        domain="inventory",
        filename="inventory.xlsx",
        file_bytes=xlsx_buf.getvalue(),
        mapping_rules={
            "source_record_id": "rec_id",
            "sku": "sku",
            "location_code": "loc",
            "on_hand": "on_hand",
            "source_updated_at": "updated_at",
        },
    )

    # 4. Import newer prices via CSV - 2026-11-30
    _import_dataset(
        phase3_client,
        headers,
        name="Prices CSV",
        source_type="csv_file",
        domain="prices",
        filename="prices.csv",
        file_bytes=(
            b"id,sku,channel,curr,list_p,sale_p,cost_p,ts\n"
            b"PR-1,SHOE-BLK-10,WEB,USD,120.00,99.50,60.00,2026-11-30T10:00:00Z\n"
        ),
        mapping_rules={
            "source_record_id": "id",
            "sku": "sku",
            "channel_code": "channel",
            "currency": "curr",
            "list_price": "list_p",
            "sale_price": "sale_p",
            "cost_basis": "cost_p",
            "source_updated_at": "ts",
        },
    )

    # Verify data quality surfaces temporal mismatch warning explicitly
    quality = phase3_client.get("/api/v1/canonical/data-quality", headers=headers)
    assert quality.status_code == 200
    q_data = quality.json()
    assert q_data["domain_coverage"]["products"] == 1
    assert q_data["domain_coverage"]["product_variants"] == 1
    assert q_data["domain_coverage"]["inventory"] == 1
    assert q_data["domain_coverage"]["prices"] == 1
    assert any(w["code"] == "STALE_INVENTORY_VS_PRICING" for w in q_data["temporal_warnings"])

    # Snapshot reproducibility: same state yields identical content_hash
    snap1 = phase3_client.post(
        "/api/v1/snapshots", headers=headers, json={"name": "Snapshot 1"}
    )
    snap2 = phase3_client.post(
        "/api/v1/snapshots", headers=headers, json={"name": "Snapshot 2"}
    )
    assert snap1.status_code == 201
    assert snap2.status_code == 201
    assert snap1.json()["status"] == "stale_warning"
    assert snap1.json()["content_hash"] == snap2.json()["content_hash"]

    # Fresh inventory matching pricing timestamp -> new snapshot changes hash and becomes ready
    _import_dataset(
        phase3_client,
        headers,
        name="Fresh Inventory CSV",
        source_type="csv_file",
        domain="inventory",
        filename="fresh_inv.csv",
        file_bytes=b"id,sku,loc,qty,ts\nINV-1,SHOE-BLK-10,NYC-01,10,2026-11-30T10:05:00Z\n",
        mapping_rules={
            "source_record_id": "id",
            "sku": "sku",
            "location_code": "loc",
            "on_hand": "qty",
            "source_updated_at": "ts",
        },
    )
    snap3 = phase3_client.post(
        "/api/v1/snapshots", headers=headers, json={"name": "Snapshot Fresh"}
    )
    assert snap3.status_code == 201
    assert snap3.json()["status"] == "ready"
    assert snap3.json()["content_hash"] != snap1.json()["content_hash"]


def test_integration_and_snapshot_tenant_isolation(phase3_client: TestClient) -> None:
    a_headers = _register(phase3_client, "a@one.example", "Tenant A")
    b_headers = _register(phase3_client, "b@two.example", "Tenant B")

    run_detail = _import_dataset(
        phase3_client,
        a_headers,
        name="Tenant A Products",
        source_type="csv_file",
        domain="products",
        filename="a_products.csv",
        file_bytes=b"id,code,name\nA1,SKU-A,Alpha Item\n",
        mapping_rules={"source_product_id": "id", "sku_code": "code", "name": "name"},
    )
    a_conn_id = run_detail["connection_id"]
    a_sync_id = run_detail["id"]
    a_snap_id = phase3_client.post(
        "/api/v1/snapshots", headers=a_headers, json={"name": "A Snap"}
    ).json()["id"]

    # Tenant B cannot see or access Tenant A integrations, sync runs, canonical data, or snapshots
    assert phase3_client.get("/api/v1/integrations", headers=b_headers).json() == []
    assert (
        phase3_client.post(f"/api/v1/integrations/{a_conn_id}/test", headers=b_headers).status_code
        == 404
    )
    assert (
        phase3_client.get(
            f"/api/v1/integrations/sync-runs/{a_sync_id}", headers=b_headers
        ).status_code
        == 404
    )
    assert (
        phase3_client.get("/api/v1/canonical/summary", headers=b_headers).json()["domain_counts"][
            "products"
        ]
        == 0
    )
    assert phase3_client.get("/api/v1/snapshots", headers=b_headers).json() == []
    assert (
        phase3_client.get(f"/api/v1/snapshots/{a_snap_id}", headers=b_headers).status_code == 404
    )
