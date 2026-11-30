"""Integration tests for Findings, Financial Exposure, AI Root Cause, Retesting & Readiness."""

import json
import uuid
from collections.abc import Generator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from ai.providers.base import AIProvider, AIProviderError, AIProviderResponse
from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.modules.canonical_data.models import DigitalTwinSnapshot, Price
from backend.app.modules.findings.lifecycle import enrich_findings_for_audit
from backend.app.modules.findings.routes import get_root_cause_ai_provider_override
from backend.app.modules.simulations.routes import get_simulation_job_queue
from backend.app.workers.queue import InMemorySimulationQueue
from backend.app.workers.simulation_worker import SimulationWorker
from backend.tests.test_digital_twin_api import _register
from backend.tests.test_simulations_api import _setup_campaign_inputs
from simulation.digital_twin.models import TwinInventoryPosition, TwinOrder, TwinOrderLine
from simulation.invariants.auditor import InvariantAuditor


class HallucinatingTraceAIProvider(AIProvider):
    """Stub AI provider citing a fabricated trace ID not present in verified evidence."""

    @property
    def provider_name(self) -> str:
        return "stub_hallucinating"

    @property
    def model_name(self) -> str:
        return "stub-v1"

    def generate_structured(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2000
    ) -> AIProviderResponse:
        del system_prompt, user_prompt, max_tokens
        return AIProviderResponse(
            raw_text=json.dumps(
                {
                    "summary": "Explaining finding with fabricated trace.",
                    "confirmed_facts": ["Observed failure"],
                    "hypotheses": ["Possible lock issue"],
                    "cited_trace_ids": ["00000000-0000-0000-0000-000000000999"],
                    "remediation_options": ["Review policy settings"],
                }
            ),
            provider=self.provider_name,
            model_name=self.model_name,
        )


class FailingExplainAIProvider(AIProvider):
    """Stub AI provider raising AIProviderError."""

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
        raise AIProviderError("Simulated AI outage during explanation")


@pytest.fixture
def phase10_app_and_client(
    tmp_path: Path,
) -> Generator[tuple[Any, TestClient, InMemorySimulationQueue], None, None]:
    """TestClient backed by freshly migrated SQLite DB (0001..0010)."""
    db_file = tmp_path / "phase10_test.db"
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
        app.dependency_overrides.pop(get_root_cause_ai_provider_override, None)


def test_readiness_ready_and_inconclusive_states(
    phase10_app_and_client: tuple[Any, TestClient, InMemorySimulationQueue],
) -> None:
    app, client, job_queue = phase10_app_and_client
    headers = _register(client, "ready@retail.example", "Ready Retail")
    refs = _setup_campaign_inputs(client, headers)

    # 1. Draft / 0-transaction run is INCONCLUSIVE (never READY just because 0 failures)
    draft_run = client.post(
        "/api/v1/simulations",
        headers=headers,
        json={
            "name": "Draft Incomplete Run",
            "campaign_version_id": refs["campaign_version_id"],
            "snapshot_id": refs["snapshot_id"],
            "business_configuration_version_id": refs["business_configuration_version_id"],
            "channel_codes": ["ONLINE"],
            "location_codes": ["NYC-01"],
            "persona_ids": [refs["persona_id"]],
            "scenario_ids": [refs["scenario_id"]],
            "journey_count": 1,
            "concurrency_level": 1,
        },
    ).json()
    inc_draft = client.post(
        "/api/v1/readiness/evaluate",
        headers=headers,
        json={"simulation_run_id": draft_run["id"]},
    )
    assert inc_draft.status_code == 200, inc_draft.text
    assert inc_draft.json()["decision"] == "INCONCLUSIVE"
    assert len(inc_draft.json()["inconclusive_reasons"]) >= 2

    # 2. Complete run covering all channels, scenarios, ready snapshot, and verified cost -> READY
    client.post(f"/api/v1/simulations/{draft_run['id']}/start", headers=headers)
    worker = SimulationWorker(session_factory=app.state.db_manager.session, job_queue=job_queue)
    worker.process_next_job()

    ready_eval = client.post(
        "/api/v1/readiness/evaluate",
        headers=headers,
        json={"simulation_run_id": draft_run["id"]},
    )
    assert ready_eval.status_code == 200, ready_eval.text
    assert ready_eval.json()["decision"] == "READY"
    assert ready_eval.json()["blocking_finding_ids"] == []
    assert ready_eval.json()["inconclusive_reasons"] == []

    # 3. Missing channel coverage (configured ONLINE + POS, only ONLINE executed) -> INCONCLUSIVE
    ch_pos = client.post(
        "/api/v1/channels",
        headers=headers,
        json={"code": "POS", "name": "Store POS", "channel_type": "pos", "currency": "USD"},
    )
    assert ch_pos.status_code == 201
    partial_ch_run = client.post(
        "/api/v1/simulations",
        headers=headers,
        json={
            "name": "Missing POS Coverage Run",
            "campaign_version_id": refs["campaign_version_id"],
            "snapshot_id": refs["snapshot_id"],
            "business_configuration_version_id": refs["business_configuration_version_id"],
            "channel_codes": ["ONLINE", "POS"],
            "location_codes": ["NYC-01"],
            "persona_ids": [refs["persona_id"]],
            "scenario_ids": [refs["scenario_id"]],
            "journey_count": 1,
            "concurrency_level": 1,
            "auto_start": True,
        },
    ).json()
    worker.process_next_job()
    inc_cov = client.post(
        "/api/v1/readiness/evaluate",
        headers=headers,
        json={"simulation_run_id": partial_ch_run["id"]},
    )
    assert inc_cov.status_code == 200
    assert inc_cov.json()["decision"] == "INCONCLUSIVE"
    assert any("POS" in r for r in inc_cov.json()["inconclusive_reasons"])

    # 4. Missing cost_basis (UNVERIFIED margin) or temporal snapshot warning -> INCONCLUSIVE
    db = app.state.db_manager.session()
    try:
        snap = db.get(DigitalTwinSnapshot, uuid.UUID(refs["snapshot_id"]))
        assert snap is not None
        snap.temporal_warnings = [{"code": "STALE_INVENTORY_VS_PRICING"}]
        for pr in db.query(Price).all():
            pr.cost_basis = None
        db.commit()
    finally:
        db.close()

    unverified_run = client.post(
        "/api/v1/simulations",
        headers=headers,
        json={
            "name": "Unverified Cost & Stale Snap Run",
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
    worker.process_next_job()
    inc_unv = client.post(
        "/api/v1/readiness/evaluate",
        headers=headers,
        json={"simulation_run_id": unverified_run["id"]},
    )
    assert inc_unv.status_code == 200
    assert inc_unv.json()["decision"] == "INCONCLUSIVE"
    assert any("INV_MARGIN_FLOOR" in r for r in inc_unv.json()["inconclusive_reasons"])


def test_blocked_findings_ai_root_cause_retest_history_and_isolation(
    phase10_app_and_client: tuple[Any, TestClient, InMemorySimulationQueue],
) -> None:
    app, client, job_queue = phase10_app_and_client
    headers_a = _register(client, "fa@retail.example", "Findings A")
    headers_b = _register(client, "fb@retail.example", "Findings B")
    refs = _setup_campaign_inputs(client, headers_a)

    # Create and execute clean simulation run
    sim = client.post(
        "/api/v1/simulations",
        headers=headers_a,
        json={
            "name": "Blocked Finding Flow",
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

    # Introduce an oversell / negative-stock violation inside the twin and re-audit linked to run
    db = app.state.db_manager.session()
    try:
        pos = db.query(TwinInventoryPosition).filter_by(twin_id=twin_id).first()
        assert pos is not None
        pos.on_hand = -1
        dup_ord = TwinOrder(
            twin_id=twin_id,
            tenant_id=uuid.UUID(done_sim["tenant_id"]),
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
        db.add(dup_ord)
        db.flush()
        db.add(
            TwinOrderLine(
                twin_id=twin_id,
                tenant_id=uuid.UUID(done_sim["tenant_id"]),
                order_id=dup_ord.id,
                sku="SKU-RACE-1",
                quantity=1,
                unit_price=Decimal("100.00"),
                unit_cost_basis=Decimal("50.00"),
                line_total=Decimal("100.00"),
            )
        )
        bundle = InvariantAuditor().audit_twin(
            db,
            tenant_id=uuid.UUID(done_sim["tenant_id"]),
            twin_id=twin_id,
        )
        enrich_findings_for_audit(
            db,
            tenant_id=uuid.UUID(done_sim["tenant_id"]),
            twin_id=twin_id,
            findings=bundle.findings,
            simulation_run_id=uuid.UUID(run_id),
            campaign_version_id=uuid.UUID(refs["campaign_version_id"]),
        )
        db.commit()
    finally:
        db.close()

    # 1. Readiness must be BLOCKED due to confirmed critical violations
    blocked_eval = client.post(
        "/api/v1/readiness/evaluate",
        headers=headers_a,
        json={"simulation_run_id": run_id},
    )
    assert blocked_eval.status_code == 200
    assert blocked_eval.json()["decision"] == "BLOCKED"
    assert len(blocked_eval.json()["blocking_finding_ids"]) >= 1
    assert blocked_eval.json()["financial_exposure_summary"]["is_estimate"] is True

    # 2. List & filter findings
    findings = client.get(
        "/api/v1/findings?severity=critical&sku=SKU-RACE-1", headers=headers_a
    ).json()
    assert len(findings) >= 1
    finding_id = findings[0]["id"]
    assert findings[0]["novelty_label"] == "NEW_FOR_TENANT"
    assert findings[0]["financial_exposure"]["is_estimate"] is True

    # 3. AI explanation error cases -> 422 hallucination, 503 outage (finding unchanged)
    app.dependency_overrides[get_root_cause_ai_provider_override] = (
        lambda: HallucinatingTraceAIProvider()
    )
    bad_ai = client.post(
        f"/api/v1/findings/{finding_id}/explain",
        headers=headers_a,
        json={"mode": "ai_claude"},
    )
    assert bad_ai.status_code == 422
    assert bad_ai.json()["error"]["code"] == "INVALID_AI_OUTPUT"

    app.dependency_overrides[get_root_cause_ai_provider_override] = (
        lambda: FailingExplainAIProvider()
    )
    down_ai = client.post(
        f"/api/v1/findings/{finding_id}/explain",
        headers=headers_a,
        json={"mode": "ai_claude"},
    )
    assert down_ai.status_code == 503
    assert down_ai.json()["error"]["code"] == "AI_PROVIDER_UNAVAILABLE"
    app.dependency_overrides.pop(get_root_cause_ai_provider_override, None)

    # 4. Valid deterministic AI explanation preserves facts vs hypotheses
    ok_ai = client.post(
        f"/api/v1/findings/{finding_id}/explain",
        headers=headers_a,
        json={"mode": "deterministic_fixture"},
    )
    assert ok_ai.status_code == 200, ok_ai.text
    detail = ok_ai.json()
    assert detail["ai_explanation"]["ai_assisted"] is True
    assert len(detail["ai_explanation"]["confirmed_facts"]) >= 1
    assert len(detail["ai_explanation"]["hypotheses"]) >= 1
    assert detail["finding_status"] == "open"

    # 5. Isolated retest passes on fresh twin & records retest history without rewriting old twin
    retest_res = client.post(
        f"/api/v1/findings/{finding_id}/retest",
        headers=headers_a,
        json={"resolve_on_pass": True},
    )
    assert retest_res.status_code == 200, retest_res.text
    r_data = retest_res.json()
    assert r_data["passed"] is True
    assert r_data["retest_twin_id"] != str(twin_id)
    assert r_data["finding_status"] == "resolved"
    assert r_data["history_entry"]["event_type"] == "retest_passed"

    detail_after = client.get(f"/api/v1/findings/{finding_id}", headers=headers_a).json()
    event_types = [h["event_type"] for h in detail_after["history"]]
    assert "detected" in event_types
    assert "ai_explained" in event_types
    assert "retest_passed" in event_types

    # 6. Cross-tenant isolation
    assert client.get("/api/v1/findings", headers=headers_b).json() == []
    assert client.get(f"/api/v1/findings/{finding_id}", headers=headers_b).status_code == 404
    assert client.get("/api/v1/readiness", headers=headers_b).json() == []
