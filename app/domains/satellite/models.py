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


class RadarPass(UUIDPkMixin, TenantScopedMixin, TimestampMixin, Base):
    """How strongly one Sentinel-1 pass was reflected by a plot, in decibels.

    Radar sees through cloud, so every pass is kept. Rain and soil moisture move
    the signal of a whole area, so the land around the plot is stored too.
    `acquired_at` is the time of the pass: passes that look from another angle
    differ by a decibel or more, and the time of day tells them apart.
    """

    __tablename__ = "radar_passes"
    __table_args__ = (UniqueConstraint("plot_id", "acquired_at"),)

    plot_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plots.id", ondelete="CASCADE"), index=True
    )
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    vh_db: Mapped[float] = mapped_column(Float, nullable=False)
    vv_db: Mapped[float] = mapped_column(Float, nullable=False)
    around_vh_db: Mapped[float] = mapped_column(Float, nullable=False)
    around_vv_db: Mapped[float] = mapped_column(Float, nullable=False)


def measured_on_earlier_outline(reading: SatelliteObservation | RadarPass, plot: Plot) -> bool:
    """True if the plot's outline changed after this reading was measured."""
    changed_at = plot.boundary_changed_at
    return changed_at is not None and reading.updated_at <= changed_at
