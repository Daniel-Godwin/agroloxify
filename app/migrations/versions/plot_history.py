"""Remember which plots already have their past year of satellite readings.

Revision ID: plot_history
Revises: 0006_account_safety
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "plot_history"
down_revision = "0006_account_safety"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "plots",
        sa.Column("history_collected", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    # Plots with radar passes were collected with a year of history by hand.
    op.execute(
        "UPDATE plots SET history_collected = true "
        "WHERE EXISTS (SELECT 1 FROM radar_passes r WHERE r.plot_id = plots.id)"
    )


def downgrade() -> None:
    op.drop_column("plots", "history_collected")
