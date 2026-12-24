"""Rate limits, and a way to end a user's earlier sign-ins.

Revision ID: 0006_account_safety
Revises: 0005_plot_boundary_changed_at
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_account_safety"
down_revision = "0005_plot_boundary_changed_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_table(
        "rate_limits",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key", name="pk_rate_limits"),
    )
    op.create_index("ix_rate_limits_expires_at", "rate_limits", ["expires_at"])


def downgrade() -> None:
    op.drop_table("rate_limits")
    op.drop_column("users", "token_version")
