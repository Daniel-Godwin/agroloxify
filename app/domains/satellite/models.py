from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import TenantScopedMixin, TimestampMixin, UUIDPkMixin
from app.domains.plots.models import Plot


class SatelliteSource(StrEnum):
    SENTINEL_2 = "S2"
    SENTINEL_1 = "S1"
    LANDSAT_8 = "L8"
    LANDSAT_9 = "L9"


class SatelliteObservation(UUIDPkMixin, TenantScopedMixin, TimestampMixin, Base):
    """One row per (plot, acquisition_date, source), enforced by the database.

    `acquired_at` is midnight UTC of the day the image was taken.

    Index values are per-plot means, computed by clipping the raster to the plot
    polygon at ingest time. Cloud percentage is Scene Classification derived
    (S2) or NULL for radar sources.
    """

    __tablename__ = "satellite_observations"
    __table_args__ = (UniqueConstraint("plot_id", "source", "acquired_at"),)

    plot_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plots.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[SatelliteSource] = mapped_column(String(8), nullable=False)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Optical indices (may be NULL if source is radar)
    ndvi_mean: Mapped[float | None] = mapped_column(Float)
    ndwi_mean: Mapped[float | None] = mapped_column(Float)
    ndmi_mean: Mapped[float | None] = mapped_column(Float)
    evi_mean: Mapped[float | None] = mapped_column(Float)
    savi_mean: Mapped[float | None] = mapped_column(Float)

    # Radar (may be NULL if source is optical)
    rvi_mean: Mapped[float | None] = mapped_column(Float)

    cloud_pct: Mapped[float | None] = mapped_column(Float)
    thumbnail_r2_key: Mapped[str | None] = mapped_column(String(500))


def measured_on_earlier_outline(reading: SatelliteObservation, plot: Plot) -> bool:
    """True if the plot's outline changed after this reading was measured."""
    changed_at = plot.boundary_changed_at
    return changed_at is not None and reading.updated_at <= changed_at
