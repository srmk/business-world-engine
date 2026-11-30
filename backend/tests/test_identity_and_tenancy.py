"""Tests for Phase 2 identity, RBAC, onboarding, and cross-tenant isolation."""

from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app


@pytest.fixture
def migrated_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    """Provide a TestClient backed by a freshly migrated SQLite database."""
    db_file = tmp_path / "phase2_test.db"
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
        cors_origins=["http://localhost:5173"],
        jwt_secret_key="test-jwt-secret-key-at-least-32-characters-long",
    )
    app = create_app(settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def _register_tenant(
    client: TestClient,
    email: str,
    full_name: str,
    tenant_name: str,
    password: str = "StrongPass123!",
) -> dict[str, Any]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": password,
            "tenant_name": tenant_name,
        },
    )
    assert res.status_code == 201, res.text
    result: dict[str, Any] = res.json()
    return result


def _auth_header(token: str, tenant_id: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id is not None:
        headers["X-Tenant-ID"] = tenant_id
    return headers


def test_registration_login_logout_and_secret_non_exposure(migrated_client: TestClient) -> None:
    reg = _register_tenant(
        migrated_client,
        email="admin@alpha.example",
        full_name="Alpha Admin",
        tenant_name="Alpha Retail",
    )
    token = str(reg["access_token"])
    assert "password" not in str(reg).lower()
    assert "password_hash" not in str(reg)
    assert "$argon2" not in str(reg)

    # Duplicate email rejected
    dup = migrated_client.post(
        "/api/v1/auth/register",
        json={
            "email": "admin@alpha.example",
            "full_name": "Dup",
            "password": "StrongPass123!",
            "tenant_name": "Another",
        },
    )
    assert dup.status_code == 409

    # /auth/me works with valid token
    me = migrated_client.get("/api/v1/auth/me", headers=_auth_header(token))
    assert me.status_code == 200
    assert me.json()["active_tenant"]["role_name"] == "tenant_admin"

    # Wrong password rejected
    bad_login = migrated_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@alpha.example", "password": "WrongPassword123"},
    )
    assert bad_login.status_code == 401

    # Valid login issues new session token
    login_res = migrated_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@alpha.example", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200
    login_token = str(login_res.json()["access_token"])

    # Logout immediately revokes session on the server
    logout_res = migrated_client.post("/api/v1/auth/logout", headers=_auth_header(login_token))
    assert logout_res.status_code == 200
    after_logout = migrated_client.get("/api/v1/auth/me", headers=_auth_header(login_token))
    assert after_logout.status_code == 401

    # Tampered token rejected
    tampered = migrated_client.get(
        "/api/v1/auth/me", headers=_auth_header(f"{token}tamper")
    )
    assert tampered.status_code == 401


def test_onboarding_business_profile_locations_and_channels(migrated_client: TestClient) -> None:
    reg = _register_tenant(
        migrated_client,
        email="owner@retail.example",
        full_name="Retail Owner",
        tenant_name="Northwind Retail",
    )
    token = str(reg["access_token"])
    headers = _auth_header(token)

    # Incomplete onboarding still permits dashboard/status access
    status_before = migrated_client.get("/api/v1/onboarding/status", headers=headers)
    assert status_before.status_code == 200
    assert status_before.json()["dashboard_accessible"] is True
    assert status_before.json()["is_complete"] is False

    # Reject unsafe website scheme or bad timezone
    bad_profile = migrated_client.put(
        "/api/v1/business-profile",
        headers=headers,
        json={
            "business_name": "Northwind Retail",
            "industry": "Apparel",
            "country": "US",
            "default_currency": "USD",
            "timezone": "America/New_York",
            "website": "javascript:alert(1)",
        },
    )
    assert bad_profile.status_code == 422

    # Save valid business profile
    profile = migrated_client.put(
        "/api/v1/business-profile",
        headers=headers,
        json={
            "business_name": "Northwind Retail LLC",
            "industry": "Apparel & Footwear",
            "country": "us",
            "default_currency": "usd",
            "timezone": "America/New_York",
            "website": "https://northwind.example",
        },
    )
    assert profile.status_code == 200
    assert profile.json()["country"] == "US"
    assert profile.json()["default_currency"] == "USD"

    # Cannot mark complete before location + channel exist
    premature = migrated_client.post("/api/v1/onboarding/complete", headers=headers)
    assert premature.status_code == 409

    # Create store & warehouse locations
    store = migrated_client.post(
        "/api/v1/locations",
        headers=headers,
        json={
            "code": "nyc-01",
            "name": "NYC Flagship Store",
            "location_type": "store",
            "country": "US",
            "timezone": "America/New_York",
            "city": "New York",
        },
    )
    assert store.status_code == 201
    store_id = store.json()["id"]

    # Create online & POS channels and link location
    online = migrated_client.post(
        "/api/v1/channels",
        headers=headers,
        json={
            "code": "web-us",
            "name": "US Web Storefront",
            "channel_type": "online",
            "currency": "USD",
        },
    )
    assert online.status_code == 201
    channel_id = online.json()["id"]

    link = migrated_client.post(
        f"/api/v1/channels/{channel_id}/locations",
        headers=headers,
        json={"location_id": store_id, "priority": 1},
    )
    assert link.status_code == 201

    completed = migrated_client.post("/api/v1/onboarding/complete", headers=headers)
    assert completed.status_code == 200
    assert completed.json()["is_complete"] is True
    assert completed.json()["completed_steps"] == 4


def test_rbac_roles_and_team_management(migrated_client: TestClient) -> None:
    reg = _register_tenant(
        migrated_client,
        email="admin@rbac.example",
        full_name="RBAC Admin",
        tenant_name="RBAC Corp",
    )
    admin_headers = _auth_header(str(reg["access_token"]))

    # Add a viewer and a retail_operator
    viewer_res = migrated_client.post(
        "/api/v1/team/members",
        headers=admin_headers,
        json={
            "email": "viewer@rbac.example",
            "full_name": "Viewer User",
            "role_name": "viewer",
            "temporary_password": "ViewerPass123!",
        },
    )
    assert viewer_res.status_code == 201
    viewer_membership_id = viewer_res.json()["membership_id"]

    operator_res = migrated_client.post(
        "/api/v1/team/members",
        headers=admin_headers,
        json={
            "email": "operator@rbac.example",
            "full_name": "Operator User",
            "role_name": "retail_operator",
            "temporary_password": "OperatorPass123!",
        },
    )
    assert operator_res.status_code == 201

    # Cannot demote sole admin
    members = migrated_client.get("/api/v1/team/members", headers=admin_headers).json()
    admin_membership = next(m for m in members if m["email"] == "admin@rbac.example")
    sole_admin_demote = migrated_client.patch(
        f"/api/v1/team/members/{admin_membership['membership_id']}",
        headers=admin_headers,
        json={"role_name": "viewer"},
    )
    assert sole_admin_demote.status_code == 409

    # Viewer login: can read business profile, denied writes & team management
    viewer_login = migrated_client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@rbac.example", "password": "ViewerPass123!"},
    )
    assert viewer_login.status_code == 200
    viewer_headers = _auth_header(str(viewer_login.json()["access_token"]))

    assert migrated_client.get("/api/v1/locations", headers=viewer_headers).status_code == 200
    assert (
        migrated_client.post(
            "/api/v1/locations",
            headers=viewer_headers,
            json={
                "code": "S1",
                "name": "Unauthorized Store",
                "location_type": "store",
                "country": "US",
                "timezone": "UTC",
            },
        ).status_code
        == 403
    )
    assert migrated_client.get("/api/v1/team/members", headers=viewer_headers).status_code == 403

    # Operator login: can create locations, denied team management and audit logs
    op_login = migrated_client.post(
        "/api/v1/auth/login",
        json={"email": "operator@rbac.example", "password": "OperatorPass123!"},
    )
    op_headers = _auth_header(str(op_login.json()["access_token"]))
    assert (
        migrated_client.post(
            "/api/v1/locations",
            headers=op_headers,
            json={
                "code": "WH1",
                "name": "Central Warehouse",
                "location_type": "warehouse",
                "country": "US",
                "timezone": "UTC",
            },
        ).status_code
        == 201
    )
    assert migrated_client.get("/api/v1/team/members", headers=op_headers).status_code == 200
    assert (
        migrated_client.post(
            "/api/v1/team/members",
            headers=op_headers,
            json={
                "email": "x@rbac.example",
                "full_name": "Blocked",
                "role_name": "viewer",
            },
        ).status_code
        == 403
    )
    assert migrated_client.get("/api/v1/audit-logs", headers=op_headers).status_code == 403

    # Admin can promote and remove viewer
    promote = migrated_client.patch(
        f"/api/v1/team/members/{viewer_membership_id}",
        headers=admin_headers,
        json={"role_name": "qa_analyst"},
    )
    assert promote.status_code == 200
    assert promote.json()["role_name"] == "qa_analyst"

    delete_res = migrated_client.delete(
        f"/api/v1/team/members/{viewer_membership_id}",
        headers=admin_headers,
    )
    assert delete_res.status_code == 204


def test_cross_tenant_isolation_and_spoofing_denial(migrated_client: TestClient) -> None:
    tenant_a = _register_tenant(
        migrated_client,
        email="alice@tenanta.example",
        full_name="Alice A",
        tenant_name="Tenant A Corp",
    )
    tenant_b = _register_tenant(
        migrated_client,
        email="bob@tenantb.example",
        full_name="Bob B",
        tenant_name="Tenant B Corp",
    )

    a_id = str(tenant_a["active_tenant"]["id"])
    a_token = str(tenant_a["access_token"])
    b_token = str(tenant_b["access_token"])
    a_headers = _auth_header(a_token)
    b_headers = _auth_header(b_token)

    # Tenant A creates profile, location, channel, and team member
    migrated_client.put(
        "/api/v1/business-profile",
        headers=a_headers,
        json={
            "business_name": "Tenant A Secret Brand",
            "industry": "Luxury",
            "country": "US",
            "default_currency": "USD",
            "timezone": "UTC",
            "website": "https://tenanta.example",
        },
    )
    a_loc_id = migrated_client.post(
        "/api/v1/locations",
        headers=a_headers,
        json={
            "code": "A-STR",
            "name": "Tenant A Store",
            "location_type": "store",
            "country": "US",
            "timezone": "UTC",
        },
    ).json()["id"]
    a_chan_id = migrated_client.post(
        "/api/v1/channels",
        headers=a_headers,
        json={
            "code": "A-WEB",
            "name": "Tenant A Web",
            "channel_type": "online",
            "currency": "USD",
        },
    ).json()["id"]
    a_member_id = migrated_client.get("/api/v1/team/members", headers=a_headers).json()[0][
        "membership_id"
    ]

    # Tenant B creates own channel
    b_chan_id = migrated_client.post(
        "/api/v1/channels",
        headers=b_headers,
        json={
            "code": "B-WEB",
            "name": "Tenant B Web",
            "channel_type": "online",
            "currency": "USD",
        },
    ).json()["id"]

    # 1. Tenant B cannot spoof X-Tenant-ID to access Tenant A
    spoof_headers = _auth_header(b_token, tenant_id=a_id)
    assert migrated_client.get("/api/v1/business-profile", headers=spoof_headers).status_code == 403
    assert migrated_client.get("/api/v1/locations", headers=spoof_headers).status_code == 403
    assert migrated_client.get("/api/v1/team/members", headers=spoof_headers).status_code == 403

    # 2. Tenant B sees zero Tenant A data
    assert migrated_client.get("/api/v1/business-profile", headers=b_headers).json() is None
    assert migrated_client.get("/api/v1/locations", headers=b_headers).json() == []
    b_channels = migrated_client.get("/api/v1/channels", headers=b_headers).json()
    assert [c["id"] for c in b_channels] == [b_chan_id]

    # 3. Tenant B cannot mutate Tenant A's location, channel, or membership by ID
    assert (
        migrated_client.patch(
            f"/api/v1/locations/{a_loc_id}",
            headers=b_headers,
            json={"name": "Hijacked"},
        ).status_code
        == 404
    )
    assert (
        migrated_client.patch(
            f"/api/v1/channels/{a_chan_id}",
            headers=b_headers,
            json={"name": "Hijacked"},
        ).status_code
        == 404
    )
    assert (
        migrated_client.post(
            f"/api/v1/channels/{b_chan_id}/locations",
            headers=b_headers,
            json={"location_id": a_loc_id, "priority": 1},
        ).status_code
        == 404
    )
    assert (
        migrated_client.delete(
            f"/api/v1/team/members/{a_member_id}",
            headers=b_headers,
        ).status_code
        == 404
    )

    # 4. Tenant B cannot switch into or login directly to Tenant A
    assert (
        migrated_client.post(
            "/api/v1/tenants/switch",
            headers=b_headers,
            json={"tenant_id": a_id},
        ).status_code
        == 403
    )
    assert (
        migrated_client.post(
            "/api/v1/auth/login",
            json={
                "email": "bob@tenantb.example",
                "password": "StrongPass123!",
                "tenant_id": a_id,
            },
        ).status_code
        == 403
    )

    # 5. Cross-tenant administrator_user_id rejected in business profile
    b_user_id = str(tenant_b["user"]["id"])
    cross_admin = migrated_client.put(
        "/api/v1/business-profile",
        headers=a_headers,
        json={
            "business_name": "Tenant A",
            "industry": "Luxury",
            "country": "US",
            "default_currency": "USD",
            "timezone": "UTC",
            "administrator_user_id": b_user_id,
        },
    )
    assert cross_admin.status_code == 403

    # 6. Multi-tenant user added as viewer in Tenant A keeps only viewer permissions in A
    migrated_client.post(
        "/api/v1/team/members",
        headers=a_headers,
        json={
            "email": "bob@tenantb.example",
            "full_name": "Bob B",
            "role_name": "viewer",
        },
    )
    switch_to_a = migrated_client.post(
        "/api/v1/tenants/switch",
        headers=b_headers,
        json={"tenant_id": a_id},
    )
    assert switch_to_a.status_code == 200
    bob_in_a_headers = _auth_header(str(switch_to_a.json()["access_token"]))
    bob_profile = migrated_client.get("/api/v1/business-profile", headers=bob_in_a_headers)
    assert bob_profile.status_code == 200
    assert (
        migrated_client.post(
            "/api/v1/locations",
            headers=bob_in_a_headers,
            json={
                "code": "NOPE",
                "name": "Denied",
                "location_type": "store",
                "country": "US",
                "timezone": "UTC",
            },
        ).status_code
        == 403
    )
