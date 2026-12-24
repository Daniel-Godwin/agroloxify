"""Satellite ingest orchestration.

For each active plot on a given date, attempt an S2 pass. If cloud cover
disqualifies it, fall back to S1. Each image is stored once per plot, dated by
the day it was taken.

This service is called every night by app/ingest_satellite.py, and can also run
from the Celery beat scheduler (see app/workers/satellite.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from geoalchemy2.shape import to_shape
from shapely.geometry import mapping
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import log

# Readings point at farms, and saving one fails unless that table is loaded. The
# web app loads it through its routers; the nightly job and worker do not.
from app.domains.farms import models as _farms  # noqa: F401
from app.domains.plots.models import Plot
from app.domains.satellite import indices, sentinel_hub_client
from app.domains.satellite.models import SatelliteObservation, SatelliteSource


@dataclass
class IngestResult:
    plot_id: UUID
    source: SatelliteSource | None
    written: bool
    reason: str | None = None


def _midnight_utc(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


def _already_stored_result(plot_id: UUID, source: SatelliteSource) -> IngestResult:
    return IngestResult(plot_id=plot_id, source=source, written=False, reason="already_stored")


def _measure(source: SatelliteSource, geojson_geom: dict, day: date) -> dict[str, float] | None:
    """The index values of one day's image, or None if that image is unusable."""
    if source == SatelliteSource.SENTINEL_1:
        s1 = sentinel_hub_client.fetch_sentinel1_bands(geojson_geom, on_day=day)
        return None if s1 is None else indices.compute_radar(vh=s1.vh, vv=s1.vv)
    s2 = sentinel_hub_client.fetch_sentinel2_bands(geojson_geom, on_day=day)
    if s2 is None:
        return None
    optical = indices.compute_all_optical(
        blue=s2.blue,
        green=s2.green,
        red=s2.red,
        nir=s2.nir,
        swir1=s2.swir1,
        cloud_mask=s2.cloud_mask,
    )
    return {"cloud_pct": s2.cloud_pct, **optical}


class SatelliteIngestService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def ingest_plot(self, plot: Plot, *, on_date: date) -> IngestResult:
        """Store the newest usable image of one plot, as of `on_date`.

        Strategy:
            1. Try Sentinel-2 passes in the 5 days up to `on_date`, newest first.
            2. If none is usable, try Sentinel-1 passes in the last 12 days.
            3. If both fail, record an ingest miss (no row written).

        An image that is already stored is not downloaded or saved again.
        """
        # PostGIS geometry -> shapely -> GeoJSON dict for the SH client
        geojson_geom = mapping(to_shape(plot.boundary))
        try:
            result = await self._ingest_optical(plot, geojson_geom, on_date)
            if result is None:
                result = await self._ingest_radar(plot, geojson_geom, on_date)
        except sentinel_hub_client.SatelliteProviderError as e:
            log.error("satellite.provider_error", plot_id=str(plot.id), error=str(e))
            return IngestResult(
                plot_id=plot.id, source=None, written=False, reason="provider_error"
            )
        if result is not None:
            return result

        log.info("satellite.no_data", plot_id=str(plot.id), on_date=on_date.isoformat())
        return IngestResult(
            plot_id=plot.id, source=None, written=False, reason="no_acquisition_in_window"
        )

    async def _ingest_optical(
        self, plot: Plot, geojson_geom: dict, on_date: date
    ) -> IngestResult | None:
        source = SatelliteSource.SENTINEL_2
        days = sentinel_hub_client.find_sentinel2_days(
            geojson_geom, start=on_date - timedelta(days=5), end=on_date
        )
        for day in days:
            if await self._already_stored(plot.id, source, day):
                return _already_stored_result(plot.id, source)
            values = _measure(source, geojson_geom, day)
            if values is None:
                continue
            self._store(plot, source, day, **values)
            return IngestResult(plot_id=plot.id, source=source, written=True)
        return None

    async def _ingest_radar(
        self, plot: Plot, geojson_geom: dict, on_date: date
    ) -> IngestResult | None:
        source = SatelliteSource.SENTINEL_1
        days = sentinel_hub_client.find_sentinel1_days(
            geojson_geom, start=on_date - timedelta(days=12), end=on_date
        )
        for day in days:
            if await self._already_stored(plot.id, source, day):
                return _already_stored_result(plot.id, source)
            values = _measure(source, geojson_geom, day)
            if values is None:
                continue
            self._store(plot, source, day, **values)
            return IngestResult(plot_id=plot.id, source=source, written=True)
        return None

    async def _already_stored(self, plot_id: UUID, source: SatelliteSource, day: date) -> bool:
        stmt = select(SatelliteObservation.id).where(
            SatelliteObservation.plot_id == plot_id,
            SatelliteObservation.source == source,
            SatelliteObservation.acquired_at == _midnight_utc(day),
        )
        return (await self.session.execute(stmt)).first() is not None

    def _store(self, plot: Plot, source: SatelliteSource, day: date, **values: float) -> None:
        self.session.add(
            SatelliteObservation(
                farm_id=plot.farm_id,
                plot_id=plot.id,
                source=source,
                acquired_at=_midnight_utc(day),
                **values,
            )
        )

    async def remeasure_changed_plots(self) -> list[IngestResult]:
        """Measure readings again whose plot outline has changed since, whatever
        their age. A reading keeps its old values, and stays marked as being on
        the earlier outline, if clouds cover the new one on that image."""
        stmt = (
            select(SatelliteObservation, Plot)
            .join(Plot, Plot.id == SatelliteObservation.plot_id)
            .where(
                Plot.active.is_(True),
                SatelliteObservation.updated_at <= Plot.boundary_changed_at,
            )
            .order_by(SatelliteObservation.acquired_at)
        )
        results = []
        for reading, plot in (await self.session.execute(stmt)).all():
            source = SatelliteSource(reading.source)
            geojson_geom = mapping(to_shape(plot.boundary))
            try:
                values = _measure(source, geojson_geom, reading.acquired_at.astimezone(UTC).date())
            except sentinel_hub_client.SatelliteProviderError as e:
                log.error("satellite.provider_error", plot_id=str(plot.id), error=str(e))
                results.append(IngestResult(plot.id, source, False, "provider_error"))
                continue
            if values is None:
                results.append(IngestResult(plot.id, source, False, "no_usable_image"))
                continue
            for name, value in values.items():
                setattr(reading, name, value)
            # Set even if every value came out the same, or it stays outdated.
            reading.updated_at = func.now()
            results.append(IngestResult(plot.id, source, True))
        return results

    async def ingest_all_active_plots(self, *, on_date: date) -> list[IngestResult]:
        stmt = select(Plot).where(Plot.active.is_(True))
        result = await self.session.execute(stmt)
        plots = result.scalars().all()
        return [await self.ingest_plot(p, on_date=on_date) for p in plots]
