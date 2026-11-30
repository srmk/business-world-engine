"""Integration tests for simulation orchestration lifecycle, worker, retries, SSE, and isolation."""

import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from ai.providers.deterministic_scenarios import CURATED_SCENARIO_TEMPLATES
from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.modules.simulations.models import SimulationRun
from backend.app.modules.simulations.routes import get_simulation_job_queue
from backend.app.workers.queue import (
    InMemorySimulationQueue,
    RedisSimulationQueue,
    SimulationJob,
)
from backend.app.workers.simulation_worker import SimulationWorker
from backend.tests.test_digital_twin_api import _register, _seed_snapshot_and_published_policy


class FakeRedisClient:
    """Minimal in-memory Redis list stub verifying LPUSH/BRPOP/LLEN queue behavior."""

    def __init__(self) -> None:
        self._lists: dict[str, list[str]] = {}

    def lpush(self, key: str, value: str) -> int:
        self._lists.setdefault(key, []).insert(0, value)
        return len(self._lists[key])

    def brpop(self, keys: list[str], timeout: int = 1) -> tuple[str, str] | None:
        del timeout
        for key in keys:
            items = self._lists.get(key, [])
            if items:
                return key, items.pop()
        return None

    def llen(self, key: str) -> int:
        return len(self._lists.get(key, []))


@pytest.fixture
def phase9_app_and_client(
    tmp_path: Path,
) -> Generator[tuple[Any, TestClient, InMemorySimulationQueue], None, None]:
    """TestClient backed by freshly migrated SQLite DB (0001..0009) and in-memory job queue."""
    db_file = tmp_path / "phase9_test.db"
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


def _setup_campaign_inputs(client: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    # Location + Channel
    loc = client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "code": "NYC-01",
            "name": "NYC Flagship",
            "location_type": "store",
            "country": "US",
            "timezone": "America/New_York",
        },
    )
    assert loc.status_code == 201, loc.text
    ch = client.post(
        "/api/v1/channels",
        headers=headers,
        json={
            "code": "ONLINE",
            "name": "Web Store",
            "channel_type": "online",
            "currency": "USD",
        },
    )
    assert ch.status_code == 201, ch.text

    snapshot_id, cfg_ver_id = _seed_snapshot_and_published_policy(client, headers)

    # Published Campaign
    camp = client.post(
        "/api/v1/campaigns",
        headers=headers,
        json={
            "name": "Q4 Launch Campaign",
            "description": "Pre-launch verification campaign",
            "business_configuration_version_id": cfg_ver_id,
            "target_channel_codes": ["ONLINE"],
            "target_location_codes": ["NYC-01"],
            "promotion_codes": [],
            "coupon_codes": [],
            "change_reason": "Initial campaign",
        },
    )
    assert camp.status_code == 201, camp.text
    camp_id = camp.json()["id"]
    camp_ver_id = camp.json()["versions"][0]["id"]
    pub_camp = client.post(
        f"/api/v1/campaigns/{camp_id}/versions/{camp_ver_id}/publish",
        headers=headers,
        json={},
    )
    assert pub_camp.status_code == 200, pub_camp.text

    # Persona
    pers = client.post(
        "/api/v1/personas/generate",
        headers=headers,
        json={
            "categories": ["last_item_competitor"],
            "count": 1,
            "mode": "deterministic_fixture",
            "seed": 42,
            "save_to_library": True,
        },
    )
    assert pers.status_code == 200, pers.text
    persona_id = pers.json()["saved_records"][0]["id"]

    # Validated Scenario targeting SKU-RACE-1
    tpl = dict(CURATED_SCENARIO_TEMPLATES["concurrent_inventory_race"])
    tpl["actor_journeys"] = [
        {
            "actor_key": "online_racer",
            "persona_category": "last_item_competitor",
            "channel_type": "online",
            "steps": [
                {
                    "step_order": 1,
                    "command": "checkout",
                    "channel_type": "online",
                    "location_code": "NYC-01",
                    "parameters": {"sku": "SKU-RACE-1", "quantity": 1},
                }
            ],
        }
    ]
    sc = client.post(
        "/api/v1/scenarios",
        headers=headers,
        json={
            "scenario": tpl,
            "source_type": "manual",
            "business_configuration_version_id": cfg_ver_id,
            "snapshot_id": snapshot_id,
        },
    )
    assert sc.status_code == 201, sc.text
    scenario_id = sc.json()["id"]

    return {
        "campaign_version_id": camp_ver_id,
        "snapshot_id": snapshot_id,
        "business_configuration_version_id": cfg_ver_id,
        "persona_id": persona_id,
        "scenario_id": scenario_id,
    }


def test_redis_queue_round_trip() -> None:
    fake_redis = FakeRedisClient()
    q = RedisSimulationQueue(fake_redis)  # type: ignore[arg-type]
    job = SimulationJob(
        tenant_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        correlation_id="corr-123",
        enqueued_at="2026-11-30T10:00:00Z",
    )
    q.enqueue(job)
    assert q.queue_length() == 1
    popped = q.dequeue(timeout_seconds=1.0)
    assert popped == job
    assert q.queue_length() == 0


def test_simulation_lifecycle_validation_worker_sse_and_isolation(
    phase9_app_and_client: tuple[Any, TestClient, InMemorySimulationQueue],
) -> None:
    app, client, job_queue = phase9_app_and_client
    headers_a = _register(client, "sim_a@retail.example", "Sim Retail A")
    headers_b = _register(client, "sim_b@retail.example", "Sim Retail B")
    refs = _setup_campaign_inputs(client, headers_a)

    # 1. Validation rejects unknown channel
    bad = client.post(
        "/api/v1/simulations",
        headers=headers_a,
        json={
            "name": "Bad Channel Sim",
            "campaign_version_id": refs["campaign_version_id"],
            "snapshot_id": refs["snapshot_id"],
            "business_configuration_version_id": refs["business_configuration_version_id"],
            "channel_codes": ["UNKNOWN_CH"],
            "location_codes": ["NYC-01"],
            "persona_ids": [refs["persona_id"]],
            "scenario_ids": [refs["scenario_id"]],
        },
    )
    assert bad.status_code == 422

    # 2. Create draft with idempotency_key -> duplicate POST returns same run idempotently
    create_payload = {
        "name": "Q4 Concurrency Run",
        "campaign_version_id": refs["campaign_version_id"],
        "snapshot_id": refs["snapshot_id"],
        "business_configuration_version_id": refs["business_configuration_version_id"],
        "channel_codes": ["ONLINE"],
        "location_codes": ["NYC-01"],
        "persona_ids": [refs["persona_id"]],
        "scenario_ids": [refs["scenario_id"]],
        "journey_count": 3,
        "concurrency_level": 2,
        "max_total_steps": 50,
        "max_duration_seconds": 120,
        "seed": 42,
        "idempotency_key": "sim-create-1",
    }
    r1 = client.post("/api/v1/simulations", headers=headers_a, json=create_payload)
    r2 = client.post("/api/v1/simulations", headers=headers_a, json=create_payload)
    assert r1.status_code == 201, r1.text
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    run_id = r1.json()["id"]
    assert r1.json()["status"] == "draft"

    # 3. Start run -> queued; repeated start is idempotent (only 1 job enqueued)
    s1 = client.post(f"/api/v1/simulations/{run_id}/start", headers=headers_a)
    s2 = client.post(f"/api/v1/simulations/{run_id}/start", headers=headers_a)
    assert s1.status_code == 200, s1.text
    assert s2.status_code == 200
    assert s1.json()["status"] == "queued"
    assert job_queue.queue_length() == 1

    # 4. Run background worker to completion
    worker = SimulationWorker(
        session_factory=app.state.db_manager.session,
        job_queue=job_queue,
        worker_id="test-worker-1",
    )
    assert worker.process_next_job() is True

    done = client.get(f"/api/v1/simulations/{run_id}", headers=headers_a).json()
    assert done["status"] == "completed"
    assert done["completed_journeys"] == 3
    assert done["transaction_count"] == 3
    assert done["succeeded_transactions"] == 1  # only 1 unit in SKU-RACE-1
    assert done["rejected_transactions"] == 2
    assert done["invariant_passed_count"] > 0
    assert done["invariant_failed_count"] == 0
    assert any(ev["event_type"] == "simulation.completed" for ev in done["events"])

    # 5. SSE stream emits persisted events & terminal status cleanly
    sse_res = client.get(
        f"/api/v1/simulations/{run_id}/stream?max_polls=2&poll_interval_ms=20",
        headers=headers_a,
    )
    assert sse_res.status_code == 200
    assert "text/event-stream" in sse_res.headers["content-type"]
    assert "event: simulation_event" in sse_res.text
    assert "event: simulation_status" in sse_res.text
    assert '"status": "completed"' in sse_res.text

    # 6. Cross-tenant isolation
    assert client.get("/api/v1/simulations", headers=headers_b).json() == []
    assert client.get(f"/api/v1/simulations/{run_id}", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/simulations/{run_id}/cancel", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/simulations/{run_id}/stream", headers=headers_b).status_code == 404


def test_pause_resume_cancel_worker_retries_and_failure(
    phase9_app_and_client: tuple[Any, TestClient, InMemorySimulationQueue],
) -> None:
    app, client, job_queue = phase9_app_and_client
    headers = _register(client, "ops@controls.example", "Controls Retail")
    refs = _setup_campaign_inputs(client, headers)

    # 1. Pause/Resume/Cancel idempotency + mid-run checkpoint pause
    run = client.post(
        "/api/v1/simulations",
        headers=headers,
        json={
            "name": "Pause Resume Run",
            "campaign_version_id": refs["campaign_version_id"],
            "snapshot_id": refs["snapshot_id"],
            "business_configuration_version_id": refs["business_configuration_version_id"],
            "channel_codes": ["ONLINE"],
            "location_codes": ["NYC-01"],
            "persona_ids": [refs["persona_id"]],
            "scenario_ids": [refs["scenario_id"]],
            "journey_count": 3,
            "concurrency_level": 1,
            "auto_start": True,
        },
    ).json()
    run_id = run["id"]

    # Pause while queued -> paused; repeated pause is idempotent
    p1 = client.post(f"/api/v1/simulations/{run_id}/pause", headers=headers)
    p2 = client.post(f"/api/v1/simulations/{run_id}/pause", headers=headers)
    assert p1.status_code == 200 and p1.json()["status"] == "paused"
    assert p2.status_code == 200 and p2.json()["status"] == "paused"

    # Resume -> queued; repeated resume is idempotent
    res1 = client.post(f"/api/v1/simulations/{run_id}/resume", headers=headers)
    res2 = client.post(f"/api/v1/simulations/{run_id}/resume", headers=headers)
    assert res1.status_code == 200 and res1.json()["status"] == "queued"
    assert res2.status_code == 200 and res2.json()["status"] == "queued"

    # Mid-run pause hook after batch 1 -> worker checkpoints and pauses cleanly
    def pause_on_batch_2(_run: SimulationRun, batch_num: int) -> None:
        if batch_num == 2:
            client.post(f"/api/v1/simulations/{run_id}/pause", headers=headers)

    worker_p = SimulationWorker(
        session_factory=app.state.db_manager.session,
        job_queue=job_queue,
        step_hook=pause_on_batch_2,
    )
    # Drain stale duplicate queue entry if any until run becomes paused
    while job_queue.queue_length() > 0:
        worker_p.process_next_job()

    paused_state = client.get(f"/api/v1/simulations/{run_id}", headers=headers).json()
    assert paused_state["status"] == "paused"
    assert paused_state["completed_journeys"] == 2

    # Cancel from paused -> cancelled; repeated cancel is idempotent; pause on terminal -> 409
    c1 = client.post(f"/api/v1/simulations/{run_id}/cancel", headers=headers)
    c2 = client.post(f"/api/v1/simulations/{run_id}/cancel", headers=headers)
    assert c1.status_code == 200 and c1.json()["status"] == "cancelled"
    assert c2.status_code == 200 and c2.json()["status"] == "cancelled"
    assert (
        client.post(f"/api/v1/simulations/{run_id}/pause", headers=headers).status_code == 409
    )

    # 2. Worker failure & bounded retries -> transient failure recovers, permanent fails
    retry_run = client.post(
        "/api/v1/simulations",
        headers=headers,
        json={
            "name": "Retry Recovery Run",
            "campaign_version_id": refs["campaign_version_id"],
            "snapshot_id": refs["snapshot_id"],
            "business_configuration_version_id": refs["business_configuration_version_id"],
            "channel_codes": ["ONLINE"],
            "location_codes": ["NYC-01"],
            "persona_ids": [refs["persona_id"]],
            "scenario_ids": [refs["scenario_id"]],
            "journey_count": 2,
            "concurrency_level": 1,
            "max_retries": 1,
            "auto_start": True,
        },
    ).json()
    retry_id = retry_run["id"]

    attempts = {"count": 0}

    def fail_once(_run: SimulationRun, batch_num: int) -> None:
        del batch_num
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("Simulated transient worker failure")

    worker_retry = SimulationWorker(
        session_factory=app.state.db_manager.session,
        job_queue=job_queue,
        step_hook=fail_once,
    )
    worker_retry.process_next_job()  # fails attempt 1 -> re-queues
    mid = client.get(f"/api/v1/simulations/{retry_id}", headers=headers).json()
    assert mid["status"] == "queued"
    assert mid["retry_count"] == 1

    worker_retry.process_next_job()  # succeeds attempt 2!
    recovered = client.get(f"/api/v1/simulations/{retry_id}", headers=headers).json()
    assert recovered["status"] == "completed"
    assert recovered["completed_journeys"] == 2

    # Exhausting max_retries transitions cleanly to failed
    fail_run = client.post(
        "/api/v1/simulations",
        headers=headers,
        json={
            "name": "Permanent Failure Run",
            "campaign_version_id": refs["campaign_version_id"],
            "snapshot_id": refs["snapshot_id"],
            "business_configuration_version_id": refs["business_configuration_version_id"],
            "channel_codes": ["ONLINE"],
            "location_codes": ["NYC-01"],
            "persona_ids": [refs["persona_id"]],
            "scenario_ids": [refs["scenario_id"]],
            "journey_count": 1,
            "concurrency_level": 1,
            "max_retries": 0,
            "auto_start": True,
        },
    ).json()
    fail_id = fail_run["id"]

    def always_fail(_run: SimulationRun, batch_num: int) -> None:
        del batch_num
        raise RuntimeError("Persistent worker crash")

    worker_fail = SimulationWorker(
        session_factory=app.state.db_manager.session,
        job_queue=job_queue,
        step_hook=always_fail,
    )
    worker_fail.process_next_job()
    failed = client.get(f"/api/v1/simulations/{fail_id}", headers=headers).json()
    assert failed["status"] == "failed"
    assert "Persistent worker crash" in (failed["last_error"] or "")
    assert any(ev["event_type"] == "simulation.failed" for ev in failed["events"])
