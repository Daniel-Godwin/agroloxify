"""Plot domain service.

Handles polygon ingestion (from a drawn boundary or an uploaded GeoJSON/KML),
area computation via PostGIS, and the geofence check used everywhere activities
are recorded.
"""

from __future__ import annotations

from uuid import UUID

from geoalchemy2.functions import ST_Area, ST_DWithin, ST_GeomFromGeoJSON
from geoalchemy2.shape import to_shape
from geoalchemy2.types import Geography
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union
from sqlalchemy import cast, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import GeofenceViolation, NotFoundError, ValidationError
from app.domains.plots.models import Plot
from app.domains.plots.schemas import PlotUpdate, SectionIn


# Limits on what the nightly satellite job is asked to fetch. Sentinel-2 pixels
# are 10 m wide, so a smaller plot would have next to no pixels of its own.
MIN_AREA_HA = 0.05
MAX_AREA_HA = 1_000.0
# Sections may miss or share this much of the plot, for rounded corners.
SPLIT_TOLERANCE = 0.01
SECTION_SLACK_DEG = 0.00002  # about 2 m
MAX_EXTENT_DEG = 0.1  # about 11 km, which also stops long thin shapes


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
        part_of_id: UUID | None = None,
    ) -> Plot:
        area_ha = await self._measure(boundary_geojson)
        if part_of_id is not None:
            whole = await self.get(plot_id=part_of_id, farm_id=farm_id)
            self._validate_section(whole, boundary_geojson)

        plot = Plot(
            farm_id=farm_id,
            name=name,
            crop=crop,
            boundary=f"SRID=4326;{shape(boundary_geojson).wkt}",
            area_ha=area_ha,
            boundary_is_approximate=boundary_is_approximate,
            part_of_id=part_of_id,
        )
        self.session.add(plot)
        await self.session.flush()
        return plot

    async def update(self, *, plot_id: UUID, farm_id: UUID, payload: PlotUpdate) -> Plot:
        """Change the fields that were sent. A new outline is measured again, and
        marks the readings taken so far as belonging to the earlier one."""
        plot = await self.get(plot_id=plot_id, farm_id=farm_id)
        if payload.name is not None:
            plot.name = payload.name
        if "crop" in payload.model_fields_set:
            plot.crop = payload.crop
        if payload.boundary_is_approximate is not None:
            plot.boundary_is_approximate = payload.boundary_is_approximate
        if payload.boundary is not None:
            geojson = payload.boundary.model_dump()
            area_ha = await self._measure(geojson)
            outline = shape(geojson)
            if not to_shape(plot.boundary).equals_exact(outline, tolerance=1e-9):
                plot.boundary = f"SRID=4326;{outline.wkt}"
                plot.area_ha = area_ha
                plot.boundary_changed_at = func.now()
        await self.session.flush()
        return plot

    async def split(
        self, *, plot_id: UUID, farm_id: UUID, sections: list[SectionIn]
    ) -> list[Plot]:
        """Divide a plot into sections that fill it without overlapping."""
        # Locked, so that pressing the button twice can't divide it twice.
        whole = await self.get(plot_id=plot_id, farm_id=farm_id, lock=True)
        existing = select(Plot.id).where(Plot.part_of_id == plot_id).limit(1)
        if (await self.session.execute(existing)).first() is not None:
            raise ValidationError("This plot is already divided into sections.")

        saved = [
            await self.create_plot(
                farm_id=farm_id,
                name=section.name,
                boundary_geojson=section.boundary.model_dump(),
                crop=whole.crop,
                boundary_is_approximate=whole.boundary_is_approximate,
                part_of_id=whole.id,
            )
            for section in sections
        ]

        outline = to_shape(whole.boundary)
        shapes = [shape(section.boundary.model_dump()) for section in sections]
        covered = unary_union(shapes).area
        tolerance = SPLIT_TOLERANCE * outline.area
        if sum(s.area for s in shapes) - covered > tolerance:
            raise ValidationError("The sections overlap.")
        if outline.area - covered > tolerance:
            raise ValidationError("The sections have to fill the whole plot.")
        return saved

    async def remove_sections(self, *, plot_id: UUID, farm_id: UUID) -> Plot:
        """Delete a plot's sections and, through the database, their readings."""
        whole = await self.get(plot_id=plot_id, farm_id=farm_id)
        await self.session.execute(
            delete(Plot).where(Plot.part_of_id == plot_id, Plot.farm_id == farm_id)
        )
        return whole

    async def _measure(self, boundary_geojson: dict) -> float:
        """Check an outline and return its area in hectares."""
        self._validate_polygon(boundary_geojson)

        # PostGIS-computed area in hectares
        area_ha_expr = func.coalesce(
            ST_Area(cast(ST_GeomFromGeoJSON(str(boundary_geojson).replace("'", '"')), Geography))
            / 10_000.0,
            0.0,
        )
        area_result = await self.session.execute(select(area_ha_expr))
        area_ha = float(area_result.scalar_one())
        if area_ha < MIN_AREA_HA:
            raise ValidationError(
                f"This plot is too small for satellite readings. It needs at least "
                f"{MIN_AREA_HA} hectares."
            )
        if area_ha > MAX_AREA_HA:
            raise ValidationError(f"A plot can be at most {MAX_AREA_HA:,.0f} hectares.")
        return area_ha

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
        west, south, east, north = poly.bounds
        if west < -180 or east > 180 or south < -90 or north > 90:
            raise ValidationError("The corners must be longitudes and latitudes")
        if max(east - west, north - south) > MAX_EXTENT_DEG:
            raise ValidationError("The corners are too far apart to be one plot.")

    def _validate_section(self, whole: Plot, boundary_geojson: dict) -> None:
        if whole.part_of_id is not None:
            raise ValidationError("A section can't be divided into sections of its own.")
        # A little slack, because corners on the edge are rounded when stored.
        if not to_shape(whole.boundary).buffer(SECTION_SLACK_DEG).covers(shape(boundary_geojson)):
            raise ValidationError("A section has to lie inside the plot it is part of.")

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

    async def get(self, *, plot_id: UUID, farm_id: UUID, lock: bool = False) -> Plot:
        stmt = select(Plot).where(Plot.id == plot_id, Plot.farm_id == farm_id)
        if lock:
            stmt = stmt.with_for_update()
        plot = (await self.session.execute(stmt)).scalar_one_or_none()
        if plot is None:
            raise NotFoundError("Plot not found")
        return plot

    async def list_for_farm(self, *, farm_id: UUID) -> list[Plot]:
        # Sections are saved in one go, so they share a creation time.
        stmt = select(Plot).where(Plot.farm_id == farm_id).order_by(Plot.created_at, Plot.name)
        return list((await self.session.execute(stmt)).scalars().all())
