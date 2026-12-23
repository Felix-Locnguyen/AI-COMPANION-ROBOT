"""GĐ4.5 — users.active_model_id: não active toàn cục cho gateway /v1.

Revision ID: e3f4a5b6c7d8
Revises: a2b3c4d5e6f7
Create Date: 2026-12-24
"""
from alembic import op
import sqlalchemy as sa

revision = "e3f4a5b6c7d8"
down_revision = "a2b3c4d5e6f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "active_model_id",
            sa.Integer(),
            sa.ForeignKey("models.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "active_model_id")
