"""Tests for enterprise authentication, registration, password reset, and demo access."""

from pathlib import Path

import httpx
import pytest

from backend.app.core.config import Settings
from backend.app.main import create_app


@pytest.mark.asyncio
async def test_auth_register_login_me_logout_forgot_and_demo(tmp_path: Path) -> None:
    db_file = tmp_path / "auth_e2e.db"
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
            # 1. Reject weak password / unaccepted terms
            bad_reg = await client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Aarav Mehta",
                    "email": "aarav@acme-retail.in",
                    "company_name": "Acme Retail Pvt Ltd",
                    "password": "weak",
                    "accepted_terms": False,
                },
            )
            assert bad_reg.status_code == 422

            # 2. Register new user -> redirects to /onboarding
            reg_res = await client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Aarav Mehta",
                    "email": "Aarav@Acme-Retail.in",
                    "company_name": "Acme Retail Pvt Ltd",
                    "password": "StrongPass!2026",
                    "accepted_terms": True,
                },
            )
            assert reg_res.status_code == 201
            reg_data = reg_res.json()["data"]
            assert reg_data["redirect_to"] == "/onboarding"
            assert reg_data["user"]["email"] == "aarav@acme-retail.in"
            assert reg_data["user"]["onboarding_completed"] is False
            assert "password_hash" not in reg_data["user"]

            # 3. Duplicate registration returns 409 Conflict
            dup_res = await client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Aarav Mehta",
                    "email": "aarav@acme-retail.in",
                    "company_name": "Acme Retail Pvt Ltd",
                    "password": "StrongPass!2026",
                    "accepted_terms": True,
                },
            )
            assert dup_res.status_code == 409

            # 4. Invalid login returns 401
            bad_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "aarav@acme-retail.in",
                    "password": "WrongPassword!1",
                    "remember_me": False,
                },
            )
            assert bad_login.status_code == 401

            # 5. Valid login with remember_me -> token + /me -> logout revokes session
            login_res = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "aarav@acme-retail.in",
                    "password": "StrongPass!2026",
                    "remember_me": True,
                },
            )
            assert login_res.status_code == 200
            token = login_res.json()["data"]["access_token"]

            me_res = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert me_res.status_code == 200
            assert me_res.json()["data"]["company_name"] == "Acme Retail Pvt Ltd"

            logout_res = await client.post(
                "/api/v1/auth/logout",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert logout_res.status_code == 200
            assert logout_res.json()["data"]["revoked"] is True

            # Revoked token rejected
            me_after = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert me_after.status_code == 401

            # 6. Forgot password returns neutral confirmation without user enumeration
            fp_res = await client.post(
                "/api/v1/auth/forgot-password",
                json={"email": "unknown-user@example.com"},
            )
            assert fp_res.status_code == 200
            assert fp_res.json()["data"]["submitted"] is True

            # 7. UrbanStyle Demo Access -> onboarding_completed=True, redirect_to="/"
            demo_res = await client.post("/api/v1/auth/demo")
            assert demo_res.status_code == 200
            demo_data = demo_res.json()["data"]
            assert demo_data["redirect_to"] == "/"
            assert demo_data["user"]["is_demo"] is True
            assert demo_data["user"]["onboarding_completed"] is True
            assert demo_data["user"]["company_name"] == "UrbanStyle"
            assert demo_data["user"]["retailer_id"] is not None
