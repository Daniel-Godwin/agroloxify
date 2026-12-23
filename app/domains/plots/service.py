"""Plot domain service.

Handles polygon ingestion (from a drawn boundary or an uploaded GeoJSON/KML),
area computation via PostGIS, and the geofence check used everywhere activities
are recorded.
"""

from __future__ import annotations

from uuid import UUID

from geoalchemy2.functions import ST_Area, ST_DWithin, ST_GeomFromGeoJSON
from geoalchemy2.types import Geography
from shapely.geometry import Polygon, shape
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import GeofenceViolation, NotFoundError, ValidationError
from app.domains.plots.models import Plot


class PlotService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ---------- creation ----------

    async def create_plot(
        self,
        *,
        farm_id: UUID,
        name: str,
        boundary_geojson: dict,
        crop: str | None = None,
        boundary_is_approximate: bool = False,
    ) -> Plot:
        self._validate_polygon(boundary_geojson)

        # PostGIS-computed area in hectares
        area_ha_expr = func.coalesce(
            ST_Area(cast(ST_GeomFromGeoJSON(str(boundary_geojson).replace("'", '"')), Geography))
            / 10_000.0,
            0.0,
        )
        area_result = await self.session.execute(select(area_ha_expr))
        area_ha = float(area_result.scalar_one())
        if area_ha <= 0.0:
            raise ValidationError("Polygon has zero area")

        plot = Plot(
            farm_id=farm_id,
            name=name,
            crop=crop,
            boundary=f"SRID=4326;{shape(boundary_geojson).wkt}",
            area_ha=area_ha,
            boundary_is_approximate=boundary_is_approximate,
        )
        self.session.add(plot)
        await self.session.flush()
        return plot

    def _validate_polygon(self, geojson_geom: dict) -> None:
        if geojson_geom.get("type") != "Polygon":
            raise ValidationError("Boundary must be a GeoJSON Polygon")
        try:
            poly: Polygon = shape(geojson_geom)  # type: ignore[assignment]
        except Exception as e:
            raise ValidationError(f"Invalid polygon geometry: {e}") from e
        if not poly.is_valid:
            raise ValidationError("Polygon self-intersects or is otherwise invalid")
        if poly.is_empty:
            raise ValidationError("Polygon is empty")

    # ---------- geofence enforcement ----------

    async def assert_point_in_plot(
        self,
        *,
        plot_id: UUID,
        farm_id: UUID,
        lon: float,
        lat: float,
        buffer_meters: int | None = None,
    ) -> None:
        """Raise GeofenceViolation if (lon, lat) is not inside the plot polygon
        (with a buffer to tolerate GPS noise). Uses PostGIS ST_DWithin on the
        geography type for accurate metric distances."""
        buffer = buffer_meters if buffer_meters is not None else settings.geofence_buffer_meters

        point_wkt = f"POINT({lon} {lat})"
        stmt = (
            select(
                Plot.id,
                ST_DWithin(
                    cast(Plot.boundary, Geography),
                    cast(func.ST_GeomFromText(point_wkt, 4326), Geography),
                    buffer,
                ).label("within"),
            )
            .where(Plot.id == plot_id, Plot.farm_id == farm_id)
        )
        row = (await self.session.execute(stmt)).first()
        if row is None:
            raise NotFoundError("Plot not found")
        if not row.within:
            raise GeofenceViolation(
                f"Point ({lat:.6f}, {lon:.6f}) is outside plot boundary "
                f"(buffer {buffer} m)."
            )

    # ---------- retrieval ----------

    async def get(self, *, plot_id: UUID, farm_id: UUID) -> Plot:
        stmt = select(Plot).where(Plot.id == plot_id, Plot.farm_id == farm_id)
        plot = (await self.session.execute(stmt)).scalar_one_or_none()
        if plot is None:
            raise NotFoundError("Plot not found")
        return plot

    async def list_for_farm(self, *, farm_id: UUID) -> list[Plot]:
        stmt = select(Plot).where(Plot.farm_id == farm_id).order_by(Plot.created_at)
        return list((await self.session.execute(stmt)).scalars().all())
