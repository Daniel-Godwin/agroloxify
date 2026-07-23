"""Satellite ingest orchestration.

For each active plot on a given date, attempt an S2 pass. If cloud cover
disqualifies it, fall back to S1. Persist a SatelliteObservation either way.

This service is called by the Celery beat scheduler (see app/workers/satellite.py)
and can also be triggered manually from a management endpoint.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from geoalchemy2.shape import to_shape
from shapely.geometry import mapping
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import log
from app.domains.plots.models import Plot
from app.domains.satellite import indices, sentinel_hub_client
from app.domains.satellite.models import SatelliteObservation, SatelliteSource


@dataclass
class IngestResult:
    plot_id: UUID
    source: SatelliteSource | None
    written: bool
    reason: str | None = None


class SatelliteIngestService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ingest_plot(self, plot: Plot, *, on_date: date) -> IngestResult:
        """Ingest one plot for one target date.

        Strategy:
            1. Try Sentinel-2 for the 5-day window ending on `on_date`.
            2. If unavailable or too cloudy, try Sentinel-1 for the 12-day window.
            3. If both fail, record an ingest miss (no row written).
        """
        # PostGIS geometry -> shapely -> GeoJSON dict for the SH client
        geojson_geom = mapping(to_shape(plot.boundary))

        # --- attempt optical ---
        s2 = sentinel_hub_client.fetch_sentinel2_bands(
            geojson_geom,
            start=on_date - timedelta(days=5),
            end=on_date,
        )
        if s2 is not None:
            optical = indices.compute_all_optical(
                blue=s2.blue,
                green=s2.green,
                red=s2.red,
                nir=s2.nir,
                swir1=s2.swir1,
                cloud_mask=s2.cloud_mask,
            )
            obs = SatelliteObservation(
                farm_id=plot.farm_id,
                plot_id=plot.id,
                source=SatelliteSource.SENTINEL_2,
                acquired_at=datetime.combine(s2.acquired_at, datetime.min.time()),
                cloud_pct=s2.cloud_pct,
                **optical,
            )
            self.session.add(obs)
            return IngestResult(plot_id=plot.id, source=SatelliteSource.SENTINEL_2, written=True)

        # --- fallback to radar ---
        s1 = sentinel_hub_client.fetch_sentinel1_bands(
            geojson_geom,
            start=on_date - timedelta(days=12),
            end=on_date,
        )
        if s1 is not None:
            radar = indices.compute_radar(vh=s1.vh, vv=s1.vv)
            obs = SatelliteObservation(
                farm_id=plot.farm_id,
                plot_id=plot.id,
                source=SatelliteSource.SENTINEL_1,
                acquired_at=datetime.combine(s1.acquired_at, datetime.min.time()),
                **radar,
            )
            self.session.add(obs)
            return IngestResult(plot_id=plot.id, source=SatelliteSource.SENTINEL_1, written=True)

        log.info("satellite.no_data", plot_id=str(plot.id), on_date=on_date.isoformat())
        return IngestResult(
            plot_id=plot.id, source=None, written=False, reason="no_acquisition_in_window"
        )

    async def ingest_all_active_plots(self, *, on_date: date) -> list[IngestResult]:
        stmt = select(Plot).where(Plot.active.is_(True))
        result = await self.session.execute(stmt)
        plots = result.scalars().all()
        return [await self.ingest_plot(p, on_date=on_date) for p in plots]
