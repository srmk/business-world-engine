"""Add shopper_sessions, agent_reasoning_logs, and runtime columns on simulations.

Revision ID: 0006_agent_runtime_tables
Revises: 0005_persona_and_shopper_profiles
Create Date: 2026-12-08 09:30:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_agent_runtime_tables"
down_revision: str | Sequence[str] | None = "0005_persona_and_shopper_profiles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Extend simulations and create shopper_sessions & agent_reasoning_logs tables."""
    with op.batch_alter_table("simulations") as batch_op:
        batch_op.add_column(
            sa.Column(
                "max_tool_calls_per_shopper",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("8"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "shopper_timeout_seconds",
                sa.Float(),
                nullable=False,
                server_default=sa.text("45.0"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "simulation_mode",
                sa.String(length=16),
                nullable=False,
                server_default=sa.text("'FIXED'"),
            )
        )
        batch_op.add_column(
            sa.Column("error_message", sa.Text(), nullable=True),
        )

    op.create_table(
        "shopper_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("shopper_id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.String(length=64), nullable=False),
        sa.Column("persona_type", sa.String(length=64), nullable=False),
        sa.Column("active_channel", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("tool_calls_count", sa.Integer(), nullable=False),
        sa.Column("goal_completed", sa.Boolean(), nullable=False),
        sa.Column("completion_summary", sa.Text(), nullable=False),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("session_state", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shopper_id"], ["shoppers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_shopper_sessions"),
    )
    op.create_index("ix_shopper_sessions_retailer_id", "shopper_sessions", ["retailer_id"])
    op.create_index("ix_shopper_sessions_shopper_id", "shopper_sessions", ["shopper_id"])
    op.create_index("ix_shopper_sessions_simulation_id", "shopper_sessions", ["simulation_id"])
    op.create_index(
        "ix_shopper_sessions_sim_status",
        "shopper_sessions",
        ["simulation_id", "status"],
    )

    op.create_table(
        "agent_reasoning_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("shopper_id", sa.Uuid(), nullable=False),
        sa.Column("step_num", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("selected_tool", sa.String(length=64), nullable=True),
        sa.Column("reasoning_text", sa.Text(), nullable=False),
        sa.Column("tool_arguments", sa.JSON(), nullable=False),
        sa.Column("tool_succeeded", sa.Boolean(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("candidates_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("correlation_id", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["shopper_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shopper_id"], ["shoppers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_agent_reasoning_logs"),
    )
    op.create_index(
        "ix_agent_reasoning_logs_retailer_id", "agent_reasoning_logs", ["retailer_id"]
    )
    op.create_index(
        "ix_agent_reasoning_logs_session_id", "agent_reasoning_logs", ["session_id"]
    )
    op.create_index(
        "ix_agent_reasoning_logs_shopper_id", "agent_reasoning_logs", ["shopper_id"]
    )
    op.create_index(
        "ix_agent_reasoning_logs_simulation_id", "agent_reasoning_logs", ["simulation_id"]
    )
    op.create_index(
        "ix_reasoning_sim_session_step",
        "agent_reasoning_logs",
        ["simulation_id", "session_id", "step_num"],
    )


def downgrade() -> None:
    """Drop agent_reasoning_logs, shopper_sessions, and new columns on simulations."""
    op.drop_index("ix_reasoning_sim_session_step", table_name="agent_reasoning_logs")
    op.drop_index("ix_agent_reasoning_logs_simulation_id", table_name="agent_reasoning_logs")
    op.drop_index("ix_agent_reasoning_logs_shopper_id", table_name="agent_reasoning_logs")
    op.drop_index("ix_agent_reasoning_logs_session_id", table_name="agent_reasoning_logs")
    op.drop_index("ix_agent_reasoning_logs_retailer_id", table_name="agent_reasoning_logs")
    op.drop_table("agent_reasoning_logs")

    op.drop_index("ix_shopper_sessions_sim_status", table_name="shopper_sessions")
    op.drop_index("ix_shopper_sessions_simulation_id", table_name="shopper_sessions")
    op.drop_index("ix_shopper_sessions_shopper_id", table_name="shopper_sessions")
    op.drop_index("ix_shopper_sessions_retailer_id", table_name="shopper_sessions")
    op.drop_table("shopper_sessions")

    with op.batch_alter_table("simulations") as batch_op:
        batch_op.drop_column("error_message")
        batch_op.drop_column("simulation_mode")
        batch_op.drop_column("shopper_timeout_seconds")
        batch_op.drop_column("max_tool_calls_per_shopper")
