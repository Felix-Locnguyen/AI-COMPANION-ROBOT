"""WP-01 — bảng tool_audit + usage_logs.run_id (ActionExecutor-lite).

Revision ID: b7c8d9e0f1a2
Revises: a1b2c3d4e5f6
Create Date: 2026-12-15
"""
from alembic import op
import sqlalchemy as sa

revision = "b7c8d9e0f1a2"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tool_audit",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("run_id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.BigInteger(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tool_name", sa.Text(), nullable=False),
        sa.Column("arguments", sa.JSON(), nullable=True),
        sa.Column("risk", sa.Text(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("deny_reason", sa.Text(), nullable=True),
        sa.Column("ok", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("result_preview", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("risk IN ('read','write','irreversible')", name="ck_tool_audit_risk"),
        sa.CheckConstraint("decision IN ('allowed','denied')", name="ck_tool_audit_decision"),
    )
    op.create_index("ix_tool_audit_run_id", "tool_audit", ["run_id"])
    op.add_column("usage_logs", sa.Column("run_id", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("usage_logs", "run_id")
    op.drop_index("ix_tool_audit_run_id", table_name="tool_audit")
    op.drop_table("tool_audit")
