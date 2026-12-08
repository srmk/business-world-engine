"""Authentication and retailer-isolation tests for simulation endpoints."""

import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from backend.app.core.config import Settings
from backend.app.domains.promotions.models import Campaign
from backend.app.domains.simulation.models import Simulation
from backend.app.main import create_app


@pytest.mark.asyncio
async def test_simulation_records_are_authenticated_and_retailer_scoped(
    tmp_path: Path,
) -> None:
    app = create_app(
        Settings(
            app_env="test",
            database_url=f"sqlite+aiosqlite:///{(tmp_path / 'simulation-access.db').as_posix()}",
            gemini_mode="deterministic_fallback",
        )
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            demo_login = await client.post("/api/v1/auth/demo")
            assert demo_login.status_code == 200
            demo_data = demo_login.json()["data"]
            demo_headers = {"Authorization": f"Bearer {demo_data['access_token']}"}

            registration = await client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Retailer Two",
                    "email": "retailer-two@tenant-isolation.in",
                    "company_name": "Retailer Two",
                    "password": "StrongPass!2026",
                    "accepted_terms": True,
                },
            )
            assert registration.status_code == 201
            other_headers = {
                "Authorization": f"Bearer {registration.json()['data']['access_token']}"
            }
            onboarding = await client.post(
                "/api/v1/onboarding/complete",
                headers=other_headers,
                json={
                    "configuration": {
                        "business_name": "Retailer Two",
                        "industry": "Fashion Retail",
                        "country": "IN",
                        "currency": "INR",
                        "business_description": "Independent test retailer",
                        "physical_store_count": 1,
                        "selected_channels": ["physical_retail"],
                        "inventory_model": "shared",
                    }
                },
            )
            assert onboarding.status_code == 200

            demo_retailer_id = uuid.UUID(demo_data["user"]["retailer_id"])
            async with app.state.db_manager.session() as db:
                campaign = await db.scalar(
                    select(Campaign)
                    .where(Campaign.retailer_id == demo_retailer_id)
                    .order_by(Campaign.created_at.asc())
                )
                assert campaign is not None
                simulation = Simulation(
                    retailer_id=demo_retailer_id,
                    campaign_id=campaign.id,
                    name="Tenant boundary test",
                )
                db.add(simulation)
                await db.commit()
                simulation_id = str(simulation.id)

            unauthenticated = await client.get(f"/api/v1/simulations/{simulation_id}")
            assert unauthenticated.status_code == 401

            owner_response = await client.get(
                f"/api/v1/simulations/{simulation_id}",
                headers=demo_headers,
            )
            assert owner_response.status_code == 200

            other_list = await client.get("/api/v1/simulations", headers=other_headers)
            assert other_list.status_code == 200
            assert other_list.json()["data"] == []

            for path in (
                f"/api/v1/simulations/{simulation_id}",
                f"/api/v1/simulations/{simulation_id}/status",
                f"/api/v1/simulations/{simulation_id}/events",
                f"/api/v1/simulations/{simulation_id}/stream",
            ):
                response = await client.get(path, headers=other_headers)
                assert response.status_code == 404, path
                assert response.json()["error"]["code"] == "SIMULATION_NOT_FOUND"

            foreign_cancel = await client.post(
                f"/api/v1/simulations/{simulation_id}/cancel",
                headers=other_headers,
            )
            assert foreign_cancel.status_code == 404

            unsafe_launch = await client.post(
                "/api/v1/simulations/start",
                headers=other_headers,
                json={"execute_in_background": True},
            )
            assert unsafe_launch.status_code == 403
