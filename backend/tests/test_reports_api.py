"""Integration & unit tests for BI Dashboard, 11-section Reports, and PDF/CSV Exports."""

import csv
import io
import uuid
from collections.abc import Generator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.modules.findings.lifecycle import enrich_findings_for_audit
from backend.app.modules.reports.exporters import export_report_to_csv
from backend.app.modules.simulations.routes import get_simulation_job_queue
from backend.app.workers.queue import InMemorySimulationQueue
from backend.app.workers.simulation_worker import SimulationWorker
from backend.tests.test_digital_twin_api import _register
from backend.tests.test_simulations_api import _setup_campaign_inputs
from simulation.digital_twin.models import TwinInventoryPosition, TwinOrder, TwinOrderLine
from simulation.invariants.auditor import InvariantAuditor


@pytest.fixture
def phase11_app_and_client(
    tmp_path: Path,
) -> Generator[tuple[Any, TestClient, InMemorySimulationQueue], None, None]:
    """TestClient backed by freshly migrated SQLite DB (0001..0011)."""
    db_file = tmp_path / "phase11_test.db"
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
    job_queue = InMemorySimulationQueue()
    app.dependency_overrides[get_simulation_job_queue] = lambda: job_queue
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield app, client, job_queue
    finally:
        app.dependency_overrides.pop(get_simulation_job_queue, None)


def test_csv_formula_injection_sanitization() -> None:
    payload: dict[str, Any] = {
        "generated_at": "2026-11-30T10:00:00Z",
        "executive_summary": {
            "campaign_name": "=HYPERLINK(\"http://bad.example\",\"Click\")",
            "decision": "+BLOCKED",
            "verdict": "-Blocked verdict",
            "total_journeys": 1,
            "completed_journeys": 1,
            "transaction_count": 2,
            "finding_count": 1,
        },
        "readiness_decision": {"decision": "BLOCKED", "policy_version": "v1"},
        "snapshot_and_configuration_versions": {
            "snapshot_id": "snap-1",
            "snapshot_name": "@Snapshot",
            "snapshot_status": "ready",
            "business_configuration_version_id": "cfg-1",
            "business_configuration_version_number": 1,
            "campaign_version_id": "cv-1",
            "campaign_version_number": 1,
            "seed": 42,
        },
        "test_coverage_and_limitations": {"invariant_results": [], "limitations": []},
        "scenario_execution_results": [],
        "confirmed_findings": [
            {
                "invariant_id": "INV_MARGIN",
                "category": "pricing",
                "severity": "high",
                "finding_status": "open",
                "novelty_label": "NEW_FOR_TENANT",
                "title": "=CMD|'/C calc'!A0",
                "actual_result": "Below margin",
                "financial_exposure": {"currency": "USD", "estimated_amount": "50.00"},
            }
        ],
        "evidence_and_transaction_traces": [],
        "ai_root_cause_explanations": [],
        "estimated_exposure_with_assumptions": {
            "currency": "USD",
            "total_estimated_exposure": "50.00",
            "disclaimer": "Estimate only",
            "time_horizon": "Test window",
            "assumptions": [],
        },
        "recommended_corrective_actions": [],
        "retest_history": [],
    }
    raw = export_report_to_csv("=Evil Report", payload).decode("utf-8")
    rows = list(csv.reader(io.StringIO(raw)))
    # All cells beginning with formula characters must be single-quote prefixed
    flattened = [cell for row in rows for cell in row]
    assert "'=Evil Report" in flattened
    assert "'=HYPERLINK(\"http://bad.example\",\"Click\")" in flattened
    assert "'+BLOCKED" in flattened
    assert "'-Blocked verdict" in flattened
    assert "'@Snapshot" in flattened
    assert "'=CMD|'/C calc'!A0" in flattened


def test_bi_dashboard_empty_and_end_to_end_11_section_report_and_exports(
    phase11_app_and_client: tuple[Any, TestClient, InMemorySimulationQueue],
) -> None:
    app, client, job_queue = phase11_app_and_client
    headers_a = _register(client, "rep-a@retail.example", "Report Retail A")
    headers_b = _register(client, "rep-b@retail.example", "Report Retail B")

    # 1. Empty tenant BI dashboard handles missing data gracefully
    empty_dash = client.get("/api/v1/reports/dashboard", headers=headers_a)
    assert empty_dash.status_code == 200, empty_dash.text
    empty_data = empty_dash.json()
    assert empty_data["latest_readiness"] is None
    assert empty_data["total_runs"] == 0
    assert empty_data["estimated_exposure"]["is_estimate"] is True
    assert empty_data["estimated_exposure"]["total_estimated_exposure"] == "0.00"
    assert empty_data["campaign_history"] == []

    # 2. Setup campaign, run simulation, introduce finding, explain, evaluate readiness
    refs = _setup_campaign_inputs(client, headers_a)
    sim = client.post(
        "/api/v1/simulations",
        headers=headers_a,
        json={
            "name": "Phase 11 Reporting Run",
            "campaign_version_id": refs["campaign_version_id"],
            "snapshot_id": refs["snapshot_id"],
            "business_configuration_version_id": refs["business_configuration_version_id"],
            "channel_codes": ["ONLINE"],
            "location_codes": ["NYC-01"],
            "persona_ids": [refs["persona_id"]],
            "scenario_ids": [refs["scenario_id"]],
            "journey_count": 1,
            "concurrency_level": 1,
            "auto_start": True,
        },
    ).json()
    run_id = sim["id"]
    worker = SimulationWorker(session_factory=app.state.db_manager.session, job_queue=job_queue)
    worker.process_next_job()

    done_sim = client.get(f"/api/v1/simulations/{run_id}", headers=headers_a).json()
    twin_id = uuid.UUID(done_sim["twin_id"])
    tenant_uuid = uuid.UUID(done_sim["tenant_id"])

    db = app.state.db_manager.session()
    try:
        pos = db.query(TwinInventoryPosition).filter_by(twin_id=twin_id).first()
        assert pos is not None
        pos.on_hand = -1
        ord_row = TwinOrder(
            twin_id=twin_id,
            tenant_id=tenant_uuid,
            actor_key="extra_buyer",
            channel_code="ONLINE",
            location_code="NYC-01",
            currency="USD",
            subtotal=Decimal("100.00"),
            discount_total=Decimal("0.00"),
            loyalty_discount_total=Decimal("0.00"),
            total=Decimal("100.00"),
            refunded_total=Decimal("0.00"),
            status="completed",
        )
        db.add(ord_row)
        db.flush()
        db.add(
            TwinOrderLine(
                twin_id=twin_id,
                tenant_id=tenant_uuid,
                order_id=ord_row.id,
                sku="SKU-RACE-1",
                quantity=1,
                unit_price=Decimal("100.00"),
                unit_cost_basis=Decimal("50.00"),
                line_total=Decimal("100.00"),
            )
        )
        bundle = InvariantAuditor().audit_twin(db, tenant_id=tenant_uuid, twin_id=twin_id)
        enrich_findings_for_audit(
            db,
            tenant_id=tenant_uuid,
            twin_id=twin_id,
            findings=bundle.findings,
            simulation_run_id=uuid.UUID(run_id),
            campaign_version_id=uuid.UUID(refs["campaign_version_id"]),
        )
        db.commit()
    finally:
        db.close()

    findings = client.get("/api/v1/findings", headers=headers_a).json()
    assert len(findings) >= 1
    first_finding_id = findings[0]["id"]
    explain_resp = client.post(
        f"/api/v1/findings/{first_finding_id}/explain",
        headers=headers_a,
        json={},
    )
    assert explain_resp.status_code == 200, explain_resp.text

    eval_resp = client.post(
        "/api/v1/readiness/evaluate",
        headers=headers_a,
        json={"simulation_run_id": run_id},
    )
    assert eval_resp.status_code == 200, eval_resp.text
    assert eval_resp.json()["decision"] == "BLOCKED"

    # 3. Verify BI dashboard aggregates stored outcomes & affected entities
    dash_resp = client.get("/api/v1/reports/dashboard", headers=headers_a)
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["latest_readiness"]["decision"] == "BLOCKED"
    assert dash["total_runs"] == 1
    assert dash["total_transactions"] >= 1
    assert dash["invariant_coverage"]["passed"] >= 1
    assert sum(dash["findings_by_severity"].values()) >= 1
    assert dash["estimated_exposure"]["is_estimate"] is True
    assert Decimal(dash["estimated_exposure"]["total_estimated_exposure"]) > Decimal("0.00")
    assert len(dash["campaign_history"]) == 1
    assert len(dash["version_trends"]) == 1
    assert dash["version_trends"][0]["open_findings"] >= 1

    # 4. Generate two immutable reports for same evidence -> deterministic report_hash matches
    rep1_resp = client.post(
        "/api/v1/reports",
        headers=headers_a,
        json={"simulation_run_id": run_id, "title": "Holiday Readiness Report"},
    )
    assert rep1_resp.status_code == 201, rep1_resp.text
    rep1 = rep1_resp.json()

    rep2_resp = client.post(
        "/api/v1/reports",
        headers=headers_a,
        json={"simulation_run_id": run_id, "title": "Holiday Readiness Report"},
    )
    assert rep2_resp.status_code == 201
    assert rep1["report_hash"] == rep2_resp.json()["report_hash"]

    # Check all 11 documented sections exist and preserve stored outcomes
    rp = rep1["report_payload"]
    required_sections = [
        "executive_summary",
        "readiness_decision",
        "snapshot_and_configuration_versions",
        "test_coverage_and_limitations",
        "scenario_execution_results",
        "confirmed_findings",
        "evidence_and_transaction_traces",
        "ai_root_cause_explanations",
        "estimated_exposure_with_assumptions",
        "recommended_corrective_actions",
        "retest_history",
    ]
    for sec in required_sections:
        assert sec in rp
    assert rp["executive_summary"]["decision"] == "BLOCKED"
    assert rp["readiness_decision"]["decision"] == "BLOCKED"
    assert len(rp["confirmed_findings"]) == len(findings)
    assert len(rp["ai_root_cause_explanations"]) >= 1
    assert rp["estimated_exposure_with_assumptions"]["is_estimate"] is True
    rep_exp = rp["estimated_exposure_with_assumptions"]["total_estimated_exposure"]
    assert Decimal(rep_exp) == Decimal(dash["estimated_exposure"]["total_estimated_exposure"])

    # 5. Export & download PDF and CSV
    pdf_art = client.post(
        f"/api/v1/reports/{rep1['id']}/exports",
        headers=headers_a,
        json={"format": "pdf"},
    )
    assert pdf_art.status_code == 201, pdf_art.text
    pdf_id = pdf_art.json()["id"]

    pdf_dl = client.get(
        f"/api/v1/reports/{rep1['id']}/artifacts/{pdf_id}/download",
        headers=headers_a,
    )
    assert pdf_dl.status_code == 200
    assert pdf_dl.headers["content-type"].startswith("application/pdf")
    assert pdf_dl.content.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf_dl.content
    assert b"Holiday Readiness Report" in pdf_dl.content

    csv_art = client.post(
        f"/api/v1/reports/{rep1['id']}/exports",
        headers=headers_a,
        json={"format": "csv"},
    )
    assert csv_art.status_code == 201, csv_art.text
    csv_id = csv_art.json()["id"]

    csv_dl = client.get(
        f"/api/v1/reports/{rep1['id']}/artifacts/{csv_id}/download",
        headers=headers_a,
    )
    assert csv_dl.status_code == 200
    assert "text/csv" in csv_dl.headers["content-type"]
    csv_text = csv_dl.content.decode("utf-8")
    assert "Holiday Readiness Report" in csv_text
    assert "BLOCKED" in csv_text
    assert "Estimated simulated exposure only" in csv_text

    # 6. Cross-tenant isolation (Tenant B cannot view, export, or download Tenant A's reports)
    assert client.get(f"/api/v1/reports/{rep1['id']}", headers=headers_b).status_code == 404
    assert (
        client.post(
            f"/api/v1/reports/{rep1['id']}/exports",
            headers=headers_b,
            json={"format": "csv"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/reports/{rep1['id']}/artifacts/{pdf_id}/download",
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.get("/api/v1/reports", headers=headers_b).json() == []

    # Missing simulation run returns 404
    missing_rep = client.post(
        "/api/v1/reports",
        headers=headers_a,
        json={"simulation_run_id": str(uuid.uuid4())},
    )
    assert missing_rep.status_code == 404


def test_reports_rbac_viewer_can_read_and_export_but_not_generate(
    phase11_app_and_client: tuple[Any, TestClient, InMemorySimulationQueue],
) -> None:
    app, client, job_queue = phase11_app_and_client
    headers_admin = _register(client, "rep-admin@retail.example", "Rep RBAC Co")
    refs = _setup_campaign_inputs(client, headers_admin)

    sim = client.post(
        "/api/v1/simulations",
        headers=headers_admin,
        json={
            "name": "RBAC Report Run",
            "campaign_version_id": refs["campaign_version_id"],
            "snapshot_id": refs["snapshot_id"],
            "business_configuration_version_id": refs["business_configuration_version_id"],
            "channel_codes": ["ONLINE"],
            "location_codes": ["NYC-01"],
            "persona_ids": [refs["persona_id"]],
            "scenario_ids": [refs["scenario_id"]],
            "journey_count": 1,
            "concurrency_level": 1,
            "auto_start": True,
        },
    ).json()
    rbac_worker = SimulationWorker(
        session_factory=app.state.db_manager.session, job_queue=job_queue
    )
    rbac_worker.process_next_job()

    report_id = client.post(
        "/api/v1/reports",
        headers=headers_admin,
        json={"simulation_run_id": sim["id"]},
    ).json()["id"]

    # Create a viewer member in the same tenant
    add_viewer = client.post(
        "/api/v1/team/members",
        headers=headers_admin,
        json={
            "email": "rep-viewer@retail.example",
            "full_name": "Viewer User",
            "temporary_password": "StrongPassword123!",
            "role_name": "viewer",
        },
    )
    assert add_viewer.status_code == 201, add_viewer.text

    viewer_login = client.post(
        "/api/v1/auth/login",
        json={"email": "rep-viewer@retail.example", "password": "StrongPassword123!"},
    )
    assert viewer_login.status_code == 200
    headers_viewer = {"Authorization": f"Bearer {viewer_login.json()['access_token']}"}

    # Viewer can read dashboard & reports and export PDF, but cannot generate new reports
    assert client.get("/api/v1/reports/dashboard", headers=headers_viewer).status_code == 200
    assert client.get(f"/api/v1/reports/{report_id}", headers=headers_viewer).status_code == 200
    assert (
        client.post(
            f"/api/v1/reports/{report_id}/exports",
            headers=headers_viewer,
            json={"format": "pdf"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/reports",
            headers=headers_viewer,
            json={"simulation_run_id": sim["id"]},
        ).status_code
        == 403
    )
