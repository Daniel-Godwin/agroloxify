"""Let a plot be a section of another, and store every radar pass.

Revision ID: plot_sections
Revises: 0005_plot_boundary_changed_at
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "plot_sections"
down_revision = "0005_plot_boundary_changed_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "plots", sa.Column("part_of_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_plots_part_of_id_plots", "plots", "plots", ["part_of_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index("ix_plots_part_of_id", "plots", ["part_of_id"])

    timestamp = sa.DateTime(timezone=True)
    op.create_table(
        "radar_passes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plot_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("acquired_at", timestamp, nullable=False),
        sa.Column("vh_db", sa.Float(), nullable=False),
        sa.Column("vv_db", sa.Float(), nullable=False),
        sa.Column("around_vh_db", sa.Float(), nullable=False),
        sa.Column("around_vv_db", sa.Float(), nullable=False),
        sa.Column("created_at", timestamp, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", timestamp, server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_radar_passes_farm_id_farms", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["plot_id"], ["plots.id"], name="fk_radar_passes_plot_id_plots", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_radar_passes"),
        sa.UniqueConstraint("plot_id", "acquired_at", name="uq_radar_passes_plot_id_acquired_at"),
    )
    op.create_index("ix_radar_passes_farm_id", "radar_passes", ["farm_id"])
    op.create_index("ix_radar_passes_plot_id", "radar_passes", ["plot_id"])


def downgrade() -> None:
    op.drop_table("radar_passes")
    op.drop_index("ix_plots_part_of_id", table_name="plots")
    op.drop_constraint("fk_plots_part_of_id_plots", "plots", type_="foreignkey")
    op.drop_column("plots", "part_of_id")
