"""AI Cube Pha 1 — thêm messages.input_source ('voice' | 'text').

Revision ID: a1b2c3d4e5f6
Revises: 943ba74d79ff
Create Date: 2026-12-08
"""
from alembic import op
import sqlalchemy as sa

revision = "a1b2c3d4e5f6"
down_revision = "943ba74d79ff"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("input_source", sa.Text(), nullable=False, server_default="text"),
    )
    op.create_check_constraint(
        "ck_messages_input_source",
        "messages",
        "input_source IN ('voice','text')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_messages_input_source", "messages", type_="check")
    op.drop_column("messages", "input_source")
