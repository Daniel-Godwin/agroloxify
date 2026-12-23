"""Record whether a plot boundary is only approximate.

Revision ID: 0004_plot_boundary_approx
Revises: 0003_unique_satellite_obs
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_plot_boundary_approx"
down_revision = "0003_unique_satellite_obs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "plots",
        sa.Column(
            "boundary_is_approximate", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )


def downgrade() -> None:
    op.drop_column("plots", "boundary_is_approximate")
