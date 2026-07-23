from datetime import datetime
from uuid import UUID

from geoalchemy2 import Geometry
from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import TenantScopedMixin, TimestampMixin, UUIDPkMixin


class ActivityLog(UUIDPkMixin, TenantScopedMixin, TimestampMixin, Base):
    """A worker's geofenced check-in against a task.

    The (checkin_point, checkin_at) pair is what turns a self-report into an
    attestation. checkin_point is validated against the plot boundary at write
    time using PostGIS ST_DWithin.
    """

    __tablename__ = "activity_logs"

    task_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    worker_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    plot_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plots.id", ondelete="CASCADE"), index=True
    )

    checkin_point: Mapped[str] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    checkin_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    checkout_point: Mapped[str | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326)
    )
    checkout_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    notes: Mapped[str | None] = mapped_column(Text)
