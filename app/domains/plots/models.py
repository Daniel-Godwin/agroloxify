from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, Date, DateTime, Float, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import TenantScopedMixin, TimestampMixin, UUIDPkMixin


class Plot(UUIDPkMixin, TenantScopedMixin, TimestampMixin, Base):
    """A managed area of the farm with an explicit polygon boundary.

    - `boundary` is a PostGIS Polygon in WGS84 (SRID 4326)
    - `area_ha` is derived from ST_Area(geography(boundary)) at write time
    - Plots are the unit of assignment, geofence check, and satellite observation
    """

    __tablename__ = "plots"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    crop: Mapped[str | None] = mapped_column(String(80))
    planted_at: Mapped[date | None] = mapped_column(Date)
    expected_harvest_at: Mapped[date | None] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Polygon geometry, WGS84
    boundary: Mapped[str] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=True),
        nullable=False,
    )
    area_ha: Mapped[float] = mapped_column(Float, nullable=False)
    # True until someone has marked the real corners. Readings may then include
    # land outside the plot, so the dashboard says so.
    boundary_is_approximate: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # NULL if the outline was never changed. Readings measured before this
    # moment cover the earlier outline, not the current one.
    boundary_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
