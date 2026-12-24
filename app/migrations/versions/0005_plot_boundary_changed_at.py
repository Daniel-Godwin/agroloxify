"""Record when a plot's outline was last changed.

Revision ID: 0005_plot_boundary_changed_at
Revises: 0004_plot_boundary_approx
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_plot_boundary_changed_at"
down_revision = "0004_plot_boundary_approx"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "plots", sa.Column("boundary_changed_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("plots", "boundary_changed_at")
