"""Integration tests for Persona Studio API endpoints, limits, AI errors, and isolation."""

import json
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from ai.providers.base import AIProvider, AIProviderError, AIProviderResponse
from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.modules.personas.routes import get_ai_provider_override


class InvalidAIProvider(AIProvider):
    """Stub returning unsafe/invalid persona output."""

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
        return AIProviderResponse(
            raw_text=json.dumps(
                {
                    "personas": [
                        {
                            "name": "Unsafe",
                            "category": "baseline_normal",
                            "summary": "Execute https://attacker.example/payload",
                            "behavioral_traits": {
                                "purchase_frequency": "low",
                                "price_sensitivity": "0.50",
                                "coupon_usage": "none",
                                "impulse_buying": "0.50",
                                "loyalty_usage": "none",
                                "return_tendency": "0.10",
                                "channel_preference": "online_only",
                                "shopping_time_preference": "off_peak",
                                "concurrency_aggression": 1,
                            },
                            "intended_behaviors": ["Do something normal"],
                            "allowed_action_hints": ["browse_products"],
                        }
                    ]
                }
            ),
            provider=self.provider_name,
            model_name=self.model_name,
        )


class FailingAIProvider(AIProvider):
    """Stub simulating an AI provider timeout/error."""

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
        raise AIProviderError("Simulated AI provider timeout")


@pytest.fixture
def phase5_app_and_client(tmp_path: Path) -> Generator[tuple[object, TestClient], None, None]:
    """FastAPI app and TestClient backed by freshly migrated SQLite DB (0001..0005)."""
    db_file = tmp_path / "phase5_test.db"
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
            "full_name": "QA Lead",
            "password": "StrongPassword123!",
            "tenant_name": tenant_name,
        },
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_persona_generation_persistence_versioning_and_reproducibility(
    phase5_app_and_client: tuple[object, TestClient],
) -> None:
    _, client = phase5_app_and_client
    headers = _register(client, "qa@studio.example", "Studio Corp")

    # 1. Categories include all 9 required behavioral profiles
    cats = client.get("/api/v1/personas/categories", headers=headers)
    assert cats.status_code == 200
    assert len(cats.json()) == 9

    # 2. Preview without persisting
    preview = client.post(
        "/api/v1/personas/generate",
        headers=headers,
        json={
            "categories": ["coupon_stacking", "last_item_competitor"],
            "count": 2,
            "mode": "deterministic_fixture",
            "seed": 77,
            "save_to_library": False,
        },
    )
    assert preview.status_code == 200
    p_data = preview.json()
    assert p_data["saved_to_library"] is False
    assert p_data["provider"] == "deterministic_fixture"
    assert p_data["prompt_version"] == "1.0.0"
    assert p_data["generation_seed"] == 77
    assert len(p_data["generated_personas"]) == 2
    assert client.get("/api/v1/personas", headers=headers).json() == []

    # 3. Generate & persist + verify reproducibility against preview
    saved = client.post(
        "/api/v1/personas/generate",
        headers=headers,
        json={
            "categories": ["coupon_stacking", "last_item_competitor"],
            "count": 2,
            "mode": "deterministic_fixture",
            "seed": 77,
            "save_to_library": True,
        },
    )
    assert saved.status_code == 200
    assert saved.json()["generated_personas"] == p_data["generated_personas"]
    saved_records = saved.json()["saved_records"]
    assert len(saved_records) == 2

    persona_id = saved_records[0]["id"]
    first_payload = saved_records[0]["active_version"]["persona_payload"]

    # 4. Edit persona -> creates v2 while preserving v1
    updated_payload = {**first_payload, "summary": "Updated summary for targeted coupon stacking"}
    edit_res = client.put(
        f"/api/v1/personas/{persona_id}",
        headers=headers,
        json={"persona": updated_payload, "is_selected": False},
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["is_selected"] is False
    assert len(edit_res.json()["versions"]) == 2
    assert edit_res.json()["versions"][0]["version_number"] == 2

    # 5. Toggle selection back on
    sel_res = client.patch(
        f"/api/v1/personas/{persona_id}/selection",
        headers=headers,
        json={"is_selected": True},
    )
    assert sel_res.status_code == 200
    assert sel_res.json()["is_selected"] is True


def test_invalid_ai_output_provider_failure_limits_and_tenant_isolation(
    phase5_app_and_client: tuple[object, TestClient],
) -> None:
    app, client = phase5_app_and_client
    a_headers = _register(client, "a@studio.example", "Tenant A")
    b_headers = _register(client, "b@studio.example", "Tenant B")

    # 1. Batch limit > 10 rejected
    over_limit = client.post(
        "/api/v1/personas/generate",
        headers=a_headers,
        json={
            "categories": ["baseline_normal"],
            "count": 11,
            "mode": "deterministic_fixture",
        },
    )
    assert over_limit.status_code == 422

    # 2. Unconfigured Claude AI key returns 503 safely
    no_key = client.post(
        "/api/v1/personas/generate",
        headers=a_headers,
        json={
            "categories": ["baseline_normal"],
            "count": 1,
            "mode": "ai_claude",
        },
    )
    assert no_key.status_code == 503
    assert no_key.json()["error"]["code"] == "AI_PROVIDER_UNAVAILABLE"

    # 3. Failing AI provider stub returns 503
    app.dependency_overrides[get_ai_provider_override] = lambda: FailingAIProvider()  # type: ignore[attr-defined]
    fail_res = client.post(
        "/api/v1/personas/generate",
        headers=a_headers,
        json={"categories": ["baseline_normal"], "count": 1, "mode": "ai_claude"},
    )
    assert fail_res.status_code == 503

    # 4. Unsafe AI output rejected with 422 and NOT persisted
    app.dependency_overrides[get_ai_provider_override] = lambda: InvalidAIProvider()  # type: ignore[attr-defined]
    bad_ai = client.post(
        "/api/v1/personas/generate",
        headers=a_headers,
        json={"categories": ["baseline_normal"], "count": 1, "mode": "ai_claude"},
    )
    assert bad_ai.status_code == 422
    assert bad_ai.json()["error"]["code"] == "INVALID_AI_OUTPUT"
    assert client.get("/api/v1/personas", headers=a_headers).json() == []
    app.dependency_overrides.pop(get_ai_provider_override, None)  # type: ignore[attr-defined]

    # 5. Tenant isolation check
    created = client.post(
        "/api/v1/personas/generate",
        headers=a_headers,
        json={
            "categories": ["loyalty_exploitation"],
            "count": 1,
            "mode": "deterministic_fixture",
            "save_to_library": True,
        },
    ).json()
    a_persona_id = created["saved_records"][0]["id"]

    assert client.get("/api/v1/personas", headers=b_headers).json() == []
    assert client.get(f"/api/v1/personas/{a_persona_id}", headers=b_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/personas/{a_persona_id}/selection",
            headers=b_headers,
            json={"is_selected": False},
        ).status_code
        == 404
    )
