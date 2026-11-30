"""System RBAC roles, permissions, and idempotent bootstrap seeding."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.modules.tenants.models import Permission, Role, RolePermission

PERMISSION_DEFINITIONS: dict[str, str] = {
    "tenant:read": "Read active tenant context and workspace metadata",
    "tenant:manage": "Create or administer tenant settings",
    "business:read": "Read retailer business profile and onboarding status",
    "business:write": "Update retailer business profile and onboarding state",
    "locations:read": "List stores, warehouses, and fulfillment locations",
    "locations:write": "Create and update business locations",
    "channels:read": "List sales channels and location associations",
    "channels:write": "Create and update sales channels and mappings",
    "team:read": "View tenant team members and assigned roles",
    "team:manage": "Invite, add, update roles, and remove tenant team members",
    "audit:read": "View tenant security and configuration audit logs",
    "integrations:read": "View integration connections, mappings, sync history, and quality",
    "integrations:write": "Register integrations, upload imports, edit mappings, and run syncs",
    "canonical_data:read": "Inspect normalized canonical retail data and snapshots",
    "snapshots:write": "Create immutable Digital Twin snapshots from canonical data",
    "configurations:read": "View business configurations and historical policy versions",
    "configurations:write": "Create and edit draft business configuration versions",
    "configurations:publish": "Publish immutable business configuration versions",
    "campaigns:read": "View campaigns and campaign versions",
    "campaigns:write": "Create and edit draft campaign versions",
    "campaigns:publish": "Publish immutable campaign versions",
    "personas:read": "View customer personas and behavioral templates",
    "personas:write": "Create, edit, and select customer personas",
    "personas:generate": "Generate structured customer personas via AI or fixtures",
    "scenarios:read": "View scenario templates, definitions, versions, and validation reports",
    "scenarios:write": "Create, edit, validate, and enable/disable scenarios",
    "scenarios:generate": "Generate structured test scenarios via AI or fixtures",
    "simulations:read": "View Digital Twin workspaces, inventory, orders, and transaction traces",
    "simulations:write": "Create, reset, and configure Digital Twin workspaces",
    "simulations:execute": (
        "Execute allowlisted commands and virtual actor journeys in Digital Twins"
    ),
    "findings:read": "View findings, evidence timelines, financial exposure, and retest history",
    "findings:write": "Update finding statuses, request AI root-cause notes, and trigger retests",
    "readiness:read": "View launch readiness assessments and coverage evaluations",
    "readiness:evaluate": "Run deterministic launch readiness evaluations",
    "reports:read": "View business intelligence dashboard and simulation reports",
    "reports:write": "Generate immutable simulation verification reports",
    "reports:export": "Export simulation reports as PDF and CSV artifacts",
}

ROLE_DEFINITIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "tenant_admin": (
        "Full administrative access within the tenant",
        tuple(PERMISSION_DEFINITIONS.keys()),
    ),
    "retail_operator": (
        "Manage business profile, locations, channels, integrations, policies, personas, "
        "and scenarios",
        (
            "tenant:read",
            "business:read",
            "business:write",
            "locations:read",
            "locations:write",
            "channels:read",
            "channels:write",
            "team:read",
            "integrations:read",
            "integrations:write",
            "canonical_data:read",
            "snapshots:write",
            "configurations:read",
            "configurations:write",
            "configurations:publish",
            "campaigns:read",
            "campaigns:write",
            "campaigns:publish",
            "personas:read",
            "personas:write",
            "personas:generate",
            "scenarios:read",
            "scenarios:write",
            "scenarios:generate",
            "simulations:read",
            "simulations:write",
            "simulations:execute",
            "findings:read",
            "findings:write",
            "readiness:read",
            "readiness:evaluate",
            "reports:read",
            "reports:write",
            "reports:export",
        ),
    ),
    "qa_analyst": (
        "Inspect setup, integrations, policies, campaigns, personas, and manage scenarios",
        (
            "tenant:read",
            "business:read",
            "locations:read",
            "channels:read",
            "team:read",
            "integrations:read",
            "canonical_data:read",
            "snapshots:write",
            "configurations:read",
            "campaigns:read",
            "personas:read",
            "personas:write",
            "personas:generate",
            "scenarios:read",
            "scenarios:write",
            "scenarios:generate",
            "simulations:read",
            "simulations:write",
            "simulations:execute",
            "findings:read",
            "findings:write",
            "readiness:read",
            "readiness:evaluate",
            "reports:read",
            "reports:write",
            "reports:export",
        ),
    ),
    "viewer": (
        "Read-only access to business setup, integrations, policies, personas, and scenarios",
        (
            "tenant:read",
            "business:read",
            "locations:read",
            "channels:read",
            "integrations:read",
            "canonical_data:read",
            "configurations:read",
            "campaigns:read",
            "personas:read",
            "scenarios:read",
            "simulations:read",
            "findings:read",
            "readiness:read",
            "reports:read",
            "reports:export",
        ),
    ),
}


def ensure_rbac_defaults(session: Session) -> dict[str, Role]:
    """Idempotently seed system roles and permissions, returning role lookup by name."""
    existing_perms = {
        perm.code: perm for perm in session.scalars(select(Permission)).all()
    }
    for code, description in PERMISSION_DEFINITIONS.items():
        if code not in existing_perms:
            perm = Permission(code=code, description=description)
            session.add(perm)
            existing_perms[code] = perm

    session.flush()

    existing_roles = {role.name: role for role in session.scalars(select(Role)).all()}
    for role_name, (description, _) in ROLE_DEFINITIONS.items():
        if role_name not in existing_roles:
            role = Role(name=role_name, description=description, is_system=True)
            session.add(role)
            existing_roles[role_name] = role

    session.flush()

    existing_links = {
        (rp.role_id, rp.permission_id)
        for rp in session.scalars(select(RolePermission)).all()
    }
    for role_name, (_, perm_codes) in ROLE_DEFINITIONS.items():
        role = existing_roles[role_name]
        for perm_code in perm_codes:
            perm = existing_perms[perm_code]
            key = (role.id, perm.id)
            if key not in existing_links:
                session.add(RolePermission(role_id=role.id, permission_id=perm.id))
                existing_links.add(key)

    session.flush()
    return existing_roles
