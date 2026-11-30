"""Phase 5 customer personas and persona versions tables.

Revision ID: 0005_phase5_personas
Revises: 0004_phase4_configurations
Create Date: 2026-11-30 12:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase5_personas"
down_revision: str | Sequence[str] | None = "0004_phase4_configurations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PHASE5_TENANT_TABLES = ("customer_personas", "persona_versions")


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    """Create customer persona and version history tables."""
    op.create_table(
        "customer_personas",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("is_selected", sa.Boolean(), nullable=False),
        sa.Column("active_version_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_personas")),
        sa.UniqueConstraint("tenant_id", "name", name="uq_customer_personas_tenant_name"),
    )
    op.create_index(op.f("ix_customer_personas_tenant_id"), "customer_personas", ["tenant_id"])
    op.create_index(op.f("ix_customer_personas_category"), "customer_personas", ["category"])

    op.create_table(
        "persona_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("persona_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("persona_payload", _json_type(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("prompt_version", sa.String(length=32), nullable=True),
        sa.Column("generation_seed", sa.Integer(), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["persona_id"], ["customer_personas.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_persona_versions")),
        sa.UniqueConstraint(
            "tenant_id", "persona_id", "version_number", name="uq_persona_versions_num"
        ),
    )
    op.create_index(op.f("ix_persona_versions_tenant_id"), "persona_versions", ["tenant_id"])
    op.create_index(op.f("ix_persona_versions_persona_id"), "persona_versions", ["persona_id"])

    if op.get_bind().dialect.name == "postgresql":
        for table_name in PHASE5_TENANT_TABLES:
            op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY tenant_isolation_{table_name}
                ON {table_name}
                USING (
                    tenant_id = NULLIF(
                        current_setting('app.current_tenant_id', true), ''
                    )::uuid
                )
                WITH CHECK (
                    tenant_id = NULLIF(
                        current_setting('app.current_tenant_id', true), ''
                    )::uuid
                );
                """
            )


def downgrade() -> None:
    """Drop Phase 5 customer persona tables."""
    if op.get_bind().dialect.name == "postgresql":
        for table_name in PHASE5_TENANT_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table_name} ON {table_name};")

    for table_name in reversed(PHASE5_TENANT_TABLES):
        op.drop_table(table_name)
