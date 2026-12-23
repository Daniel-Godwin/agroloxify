"""One satellite reading per plot, source and image date.

Revision ID: 0003_unique_satellite_obs
Revises: e639b7787080
Create Date: 2026-12-23
"""

from alembic import op

revision = "0003_unique_satellite_obs"
down_revision = "e639b7787080"
branch_labels = None
depends_on = None

_NAME = "uq_satellite_observations_plot_id_source_acquired_at"


def upgrade() -> None:
    op.create_unique_constraint(
        _NAME, "satellite_observations", ["plot_id", "source", "acquired_at"]
    )


def downgrade() -> None:
    op.drop_constraint(_NAME, "satellite_observations", type_="unique")
