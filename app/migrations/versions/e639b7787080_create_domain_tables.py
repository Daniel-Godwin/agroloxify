"""create_domain_tables

Revision ID: e639b7787080
Revises: 0001_enable_postgis
Create Date: 2026-07-24

Notes
-----
GeoAlchemy2 automatically emits CREATE INDEX ... USING gist for every Geometry
column defined with spatial_index=True. That happens as a side effect of
CREATE TABLE. Alembic's autogenerate does not know this, so it also emits an
op.create_index for each of those columns, which then fails with
"relation already exists".

The fix is to remove Alembic's own create_index / drop_index calls for the
spatial indexes and let GeoAlchemy2 own them. This is exactly what has been
done in this file: the four spatial indexes below are documented but NOT
created explicitly, because CREATE TABLE has already created them:

    idx_plots_boundary                 (plots.boundary)
    idx_activity_logs_checkin_point    (activity_logs.checkin_point)
    idx_activity_logs_checkout_point   (activity_logs.checkout_point)
    idx_media_assets_gps_point         (media_assets.gps_point)

Non-spatial indexes (ix_*) still need to be created explicitly.
"""

from typing import Sequence, Union

import geoalchemy2
import sqlalchemy as sa
from alembic import op

revision: str = "e639b7787080"
down_revision: Union[str, None] = "0001_enable_postgis"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---------------- farms ----------------
    op.create_table(
        "farms",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("region", sa.String(length=100), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("owner_id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_farms"),
    )
    op.create_index("ix_farms_owner_id", "farms", ["owner_id"])

    # ---------------- users ----------------
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("whatsapp_opt_in", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_users_farm_id_farms", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("phone", name="uq_users_phone"),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_phone", "users", ["phone"])
    op.create_index("ix_users_farm_id", "users", ["farm_id"])

    # ---------------- plots ----------------
    op.create_table(
        "plots",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("crop", sa.String(length=80), nullable=True),
        sa.Column("planted_at", sa.Date(), nullable=True),
        sa.Column("expected_harvest_at", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column(
            "boundary",
            geoalchemy2.types.Geometry(
                geometry_type="POLYGON", srid=4326, spatial_index=True, from_text="ST_GeomFromEWKT", name="geometry"
            ),
            nullable=False,
        ),
        sa.Column("area_ha", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_plots_farm_id_farms", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_plots"),
    )
    op.create_index("ix_plots_farm_id", "plots", ["farm_id"])
    # idx_plots_boundary is created automatically by GeoAlchemy2 — do not create here.

    # ---------------- tasks ----------------
    op.create_table(
        "tasks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("plot_id", sa.UUID(), nullable=False),
        sa.Column("assigned_to", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_to"], ["users.id"], name="fk_tasks_assigned_to_users", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_tasks_farm_id_farms", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["plot_id"], ["plots.id"], name="fk_tasks_plot_id_plots", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tasks"),
    )
    op.create_index("ix_tasks_assigned_to", "tasks", ["assigned_to"])
    op.create_index("ix_tasks_farm_id", "tasks", ["farm_id"])
    op.create_index("ix_tasks_plot_id", "tasks", ["plot_id"])

    # ---------------- activity_logs ----------------
    op.create_table(
        "activity_logs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column("worker_id", sa.UUID(), nullable=False),
        sa.Column("plot_id", sa.UUID(), nullable=False),
        sa.Column(
            "checkin_point",
            geoalchemy2.types.Geometry(
                geometry_type="POINT", srid=4326, spatial_index=True, from_text="ST_GeomFromEWKT", name="geometry"
            ),
            nullable=False,
        ),
        sa.Column("checkin_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "checkout_point",
            geoalchemy2.types.Geometry(
                geometry_type="POINT", srid=4326, spatial_index=True, from_text="ST_GeomFromEWKT", name="geometry"
            ),
            nullable=True,
        ),
        sa.Column("checkout_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_activity_logs_farm_id_farms", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["plot_id"], ["plots.id"], name="fk_activity_logs_plot_id_plots", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["task_id"], ["tasks.id"], name="fk_activity_logs_task_id_tasks", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["worker_id"], ["users.id"], name="fk_activity_logs_worker_id_users", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_activity_logs"),
    )
    op.create_index("ix_activity_logs_farm_id", "activity_logs", ["farm_id"])
    op.create_index("ix_activity_logs_plot_id", "activity_logs", ["plot_id"])
    op.create_index("ix_activity_logs_task_id", "activity_logs", ["task_id"])
    op.create_index("ix_activity_logs_worker_id", "activity_logs", ["worker_id"])
    # idx_activity_logs_checkin_point and idx_activity_logs_checkout_point are
    # created automatically by GeoAlchemy2 — do not create here.

    # ---------------- media_assets ----------------
    op.create_table(
        "media_assets",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("activity_id", sa.UUID(), nullable=True),
        sa.Column("uploaded_by", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("r2_key", sa.String(length=500), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("phash", sa.String(length=32), nullable=True),
        sa.Column("exif_captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "gps_point",
            geoalchemy2.types.Geometry(
                geometry_type="POINT", srid=4326, spatial_index=True, from_text="ST_GeomFromEWKT", name="geometry"
            ),
            nullable=True,
        ),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["activity_logs.id"], name="fk_media_assets_activity_id_activity_logs", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_media_assets_farm_id_farms", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], name="fk_media_assets_uploaded_by_users", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_media_assets"),
        sa.UniqueConstraint("r2_key", name="uq_media_assets_r2_key"),
    )
    op.create_index("ix_media_assets_activity_id", "media_assets", ["activity_id"])
    op.create_index("ix_media_assets_farm_id", "media_assets", ["farm_id"])
    op.create_index("ix_media_assets_phash", "media_assets", ["phash"])
    op.create_index("ix_media_assets_sha256", "media_assets", ["sha256"])
    op.create_index("ix_media_assets_status", "media_assets", ["status"])
    op.create_index("ix_media_assets_uploaded_by", "media_assets", ["uploaded_by"])
    # idx_media_assets_gps_point is created automatically by GeoAlchemy2 — do not create here.

    # ---------------- expenses ----------------
    op.create_table(
        "expenses",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("plot_id", sa.UUID(), nullable=True),
        sa.Column("activity_id", sa.UUID(), nullable=True),
        sa.Column("submitted_by", sa.UUID(), nullable=False),
        sa.Column("receipt_media_id", sa.UUID(), nullable=True),
        sa.Column("category", sa.String(length=24), nullable=False),
        sa.Column("amount_naira", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("supplier", sa.String(length=200), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["activity_logs.id"], name="fk_expenses_activity_id_activity_logs", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_expenses_farm_id_farms", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["plot_id"], ["plots.id"], name="fk_expenses_plot_id_plots", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["receipt_media_id"], ["media_assets.id"], name="fk_expenses_receipt_media_id_media_assets"
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"], ["users.id"], name="fk_expenses_submitted_by_users", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_expenses"),
    )
    op.create_index("ix_expenses_activity_id", "expenses", ["activity_id"])
    op.create_index("ix_expenses_farm_id", "expenses", ["farm_id"])
    op.create_index("ix_expenses_plot_id", "expenses", ["plot_id"])
    op.create_index("ix_expenses_submitted_by", "expenses", ["submitted_by"])

    # ---------------- satellite_observations ----------------
    op.create_table(
        "satellite_observations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("plot_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ndvi_mean", sa.Float(), nullable=True),
        sa.Column("ndwi_mean", sa.Float(), nullable=True),
        sa.Column("ndmi_mean", sa.Float(), nullable=True),
        sa.Column("evi_mean", sa.Float(), nullable=True),
        sa.Column("savi_mean", sa.Float(), nullable=True),
        sa.Column("rvi_mean", sa.Float(), nullable=True),
        sa.Column("cloud_pct", sa.Float(), nullable=True),
        sa.Column("thumbnail_r2_key", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_satellite_observations_farm_id_farms", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["plot_id"], ["plots.id"], name="fk_satellite_observations_plot_id_plots", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_satellite_observations"),
    )
    op.create_index("ix_satellite_observations_farm_id", "satellite_observations", ["farm_id"])
    op.create_index("ix_satellite_observations_plot_id", "satellite_observations", ["plot_id"])

    # ---------------- verification_events ----------------
    op.create_table(
        "verification_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("subject_type", sa.String(length=20), nullable=False),
        sa.Column("subject_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("evidence_refs", sa.JSON(), nullable=False),
        sa.Column("ai_verified_media_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["ai_verified_media_id"], ["media_assets.id"], name="fk_verification_events_ai_verified_media_id_media_assets", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_verification_events_farm_id_farms", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_verification_events"),
    )
    op.create_index("ix_verification_events_farm_id", "verification_events", ["farm_id"])
    op.create_index("ix_verification_events_subject_id", "verification_events", ["subject_id"])

    # ---------------- notifications ----------------
    op.create_table(
        "notifications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("farm_id", sa.UUID(), nullable=False),
        sa.Column("recipient_id", sa.UUID(), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "payload",
            sa.dialects.postgresql.JSONB() if hasattr(sa, "dialects") else sa.JSON(),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["farm_id"], ["farms.id"], name="fk_notifications_farm_id_farms", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"], ["users.id"], name="fk_notifications_recipient_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
    )
    op.create_index("ix_notifications_farm_id", "notifications", ["farm_id"])
    op.create_index("ix_notifications_recipient_id", "notifications", ["recipient_id"])
    op.create_index("ix_notifications_status", "notifications", ["status"])


def downgrade() -> None:
    # Reverse creation order to respect FK dependencies.
    # Non-spatial indexes get dropped explicitly; spatial ones fall away with
    # their table.
    op.drop_index("ix_notifications_status", table_name="notifications")
    op.drop_index("ix_notifications_recipient_id", table_name="notifications")
    op.drop_index("ix_notifications_farm_id", table_name="notifications")
    op.drop_table("notifications")

    op.drop_index("ix_verification_events_subject_id", table_name="verification_events")
    op.drop_index("ix_verification_events_farm_id", table_name="verification_events")
    op.drop_table("verification_events")

    op.drop_index("ix_satellite_observations_plot_id", table_name="satellite_observations")
    op.drop_index("ix_satellite_observations_farm_id", table_name="satellite_observations")
    op.drop_table("satellite_observations")

    op.drop_index("ix_expenses_submitted_by", table_name="expenses")
    op.drop_index("ix_expenses_plot_id", table_name="expenses")
    op.drop_index("ix_expenses_farm_id", table_name="expenses")
    op.drop_index("ix_expenses_activity_id", table_name="expenses")
    op.drop_table("expenses")

    op.drop_index("ix_media_assets_uploaded_by", table_name="media_assets")
    op.drop_index("ix_media_assets_status", table_name="media_assets")
    op.drop_index("ix_media_assets_sha256", table_name="media_assets")
    op.drop_index("ix_media_assets_phash", table_name="media_assets")
    op.drop_index("ix_media_assets_farm_id", table_name="media_assets")
    op.drop_index("ix_media_assets_activity_id", table_name="media_assets")
    op.drop_table("media_assets")

    op.drop_index("ix_activity_logs_worker_id", table_name="activity_logs")
    op.drop_index("ix_activity_logs_task_id", table_name="activity_logs")
    op.drop_index("ix_activity_logs_plot_id", table_name="activity_logs")
    op.drop_index("ix_activity_logs_farm_id", table_name="activity_logs")
    op.drop_table("activity_logs")

    op.drop_index("ix_tasks_plot_id", table_name="tasks")
    op.drop_index("ix_tasks_farm_id", table_name="tasks")
    op.drop_index("ix_tasks_assigned_to", table_name="tasks")
    op.drop_table("tasks")

    op.drop_index("ix_plots_farm_id", table_name="plots")
    op.drop_table("plots")

    op.drop_index("ix_users_farm_id", table_name="users")
    op.drop_index("ix_users_phone", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")

    op.drop_index("ix_farms_owner_id", table_name="farms")
    op.drop_table("farms")
