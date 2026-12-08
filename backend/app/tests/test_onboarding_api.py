"""Authenticated retailer onboarding persistence and environment creation tests."""

import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from backend.app.core.config import Settings
from backend.app.domains.retailers.models import Retailer, Store
from backend.app.main import create_app


@pytest.mark.asyncio
async def test_onboarding_draft_completion_and_demo_bypass(tmp_path: Path) -> None:
    db_file = tmp_path / "onboarding.db"
    app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
            gemini_mode="deterministic_fallback",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            missing_auth = await client.get("/api/v1/onboarding")
            assert missing_auth.status_code == 401

            registration = await client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Aarav Mehta",
                    "email": "aarav@acme-retail.in",
                    "company_name": "Acme Retail",
                    "password": "StrongPass!2026",
                    "accepted_terms": True,
                },
            )
            token = registration.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            initial = await client.get("/api/v1/onboarding", headers=headers)
            assert initial.status_code == 200
            assert initial.json()["data"]["status"] == "not_started"
            assert len(initial.json()["data"]["integration_systems"]) == 6
            assert all(
                item["state"] != "connected"
                for item in initial.json()["data"]["integration_systems"]
            )

            draft_configuration = {
                "business_name": "Acme Retail",
                "industry": "Fashion Retail",
                "country": "IN",
                "currency": "INR",
                "business_description": "Apparel and accessories retailer",
                "physical_store_count": 2,
                "ecommerce_website_url": "https://shop.example.com",
                "selected_channels": ["ecommerce", "physical_retail"],
                "inventory_model": "shared",
            }
            draft = await client.put(
                "/api/v1/onboarding/draft",
                headers=headers,
                json={"configuration": draft_configuration},
            )
            assert draft.status_code == 200
            assert draft.json()["data"]["status"] == "draft"

            incomplete = await client.post(
                "/api/v1/onboarding/complete",
                headers=headers,
                json={"configuration": {}},
            )
            assert incomplete.status_code == 409

            completed = await client.post(
                "/api/v1/onboarding/complete",
                headers=headers,
                json={"configuration": draft_configuration},
            )
            assert completed.status_code == 200
            completed_data = completed.json()["data"]
            assert completed_data["status"] == "completed"
            assert completed_data["retailer_name"] == "Acme Retail"
            assert completed_data["retailer_id"]

            async with app.state.db_manager.session() as db:
                retailer = await db.get(Retailer, uuid.UUID(completed_data["retailer_id"]))
                assert retailer is not None
                assert retailer.shared_inventory_enabled is True
                stores = list(
                    (
                        await db.scalars(
                            select(Store).where(Store.retailer_id == retailer.id)
                        )
                    ).all()
                )
                assert len(stores) == 3
                assert sum(store.channel_type == "physical_store" for store in stores) == 2
                assert sum(store.channel_type == "ecommerce" for store in stores) == 1

            current_user = await client.get("/api/v1/auth/me", headers=headers)
            assert current_user.json()["data"]["onboarding_completed"] is True
            assert current_user.json()["data"]["retailer_id"] == completed_data["retailer_id"]

            persisted = await client.get("/api/v1/onboarding", headers=headers)
            assert persisted.json()["data"]["configuration"]["business_name"] == "Acme Retail"

            demo = await client.post("/api/v1/auth/demo")
            demo_token = demo.json()["data"]["access_token"]
            demo_state = await client.get(
                "/api/v1/onboarding",
                headers={"Authorization": f"Bearer {demo_token}"},
            )
            assert demo_state.status_code == 200
            assert demo_state.json()["data"]["integration_systems"][0]["state"] == "demo_connected"
            demo_completion = await client.post(
                "/api/v1/onboarding/complete",
                headers={"Authorization": f"Bearer {demo_token}"},
                json={"configuration": draft_configuration},
            )
            assert demo_completion.status_code == 409
