"""Satellite ingest orchestration.

For each active plot, store every Sentinel-2 image that is clear enough, dated by
the day it was taken, and every Sentinel-1 radar pass, which clouds don't affect.
Each image is stored once per plot.

This service is called every night by app/ingest_satellite.py, and can also run
from the Celery beat scheduler (see app/workers/satellite.py).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time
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
from app.domains.satellite.models import (
    RadarPass,
    SatelliteObservation,
    SatelliteSource,
    measured_on_earlier_outline,
)


@dataclass
class IngestResult:
    plot_id: UUID
    source: SatelliteSource
    written: bool
    reason: str | None = None


def _midnight_utc(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


def _provider_error(plot: Plot, source: SatelliteSource, error: Exception) -> IngestResult:
    log.error("satellite.provider_error", plot_id=str(plot.id), error=str(error))
    return IngestResult(plot.id, source, False, "provider_error")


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
    """Yields one result per image, so that the caller can commit after each and
    keep what was saved if a later image fails."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def active_plots(self) -> list[Plot]:
        # New plots last: collecting their history takes minutes, and must not keep
        # the others waiting if the run is cut short.
        stmt = (
            select(Plot)
            .where(Plot.active.is_(True))
            .order_by(Plot.history_collected.desc(), Plot.created_at)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def ingest_plot(
        self, plot: Plot, *, start: date, end: date
    ) -> AsyncIterator[IngestResult]:
        """Store every usable image of one plot taken in [start, end].

        Images that are already stored are not downloaded or saved again.
        """
        geojson_geom = mapping(to_shape(plot.boundary))
        async for result in self._ingest_optical(plot, geojson_geom, start, end):
            yield result
        async for result in self._ingest_radar(plot, geojson_geom, start, end):
            yield result

    async def _ingest_optical(
        self, plot: Plot, geojson_geom: dict, start: date, end: date
    ) -> AsyncIterator[IngestResult]:
        source = SatelliteSource.SENTINEL_2
        stmt = select(SatelliteObservation.acquired_at).where(
            SatelliteObservation.plot_id == plot.id, SatelliteObservation.source == source
        )
        stored = set((await self.session.execute(stmt)).scalars().all())
        try:
            days = sentinel_hub_client.find_sentinel2_days(geojson_geom, start=start, end=end)
        except sentinel_hub_client.SatelliteProviderError as e:
            yield _provider_error(plot, source, e)
            return
        for day in days:
            if _midnight_utc(day) in stored:
                continue
            try:
                values = _measure(source, geojson_geom, day)
            except sentinel_hub_client.SatelliteProviderError as e:
                yield _provider_error(plot, source, e)
                continue
            if values is None:
                yield IngestResult(plot.id, source, False, "no_usable_image")
                continue
            self.session.add(
                SatelliteObservation(
                    farm_id=plot.farm_id,
                    plot_id=plot.id,
                    source=source,
                    acquired_at=_midnight_utc(day),
                    **values,
                )
            )
            yield IngestResult(plot.id, source, True)

    async def _ingest_radar(
        self, plot: Plot, geojson_geom: dict, start: date, end: date
    ) -> AsyncIterator[IngestResult]:
        """Store the passes in [start, end], and measure again those of any age
        that were taken on an outline that has changed since."""
        source = SatelliteSource.SENTINEL_1
        stmt = select(RadarPass).where(RadarPass.plot_id == plot.id)
        stored = {row.acquired_at: row for row in (await self.session.execute(stmt)).scalars()}
        outdated = [t for t, row in stored.items() if measured_on_earlier_outline(row, plot)]
        try:
            found = sentinel_hub_client.find_radar_passes(geojson_geom, start=start, end=end)
        except sentinel_hub_client.SatelliteProviderError as e:
            yield _provider_error(plot, source, e)
            return
        for acquired_at in sorted({t for t in found if t not in stored} | set(outdated)):
            try:
                strength = sentinel_hub_client.fetch_radar_strength(
                    geojson_geom, acquired_at=acquired_at
                )
            except sentinel_hub_client.SatelliteProviderError as e:
                yield _provider_error(plot, source, e)
                continue
            if strength is None:
                yield IngestResult(plot.id, source, False, "no_usable_image")
                continue
            row = stored.get(acquired_at)
            if row is None:
                row = RadarPass(farm_id=plot.farm_id, plot_id=plot.id, acquired_at=acquired_at)
                self.session.add(row)
            for name, value in asdict(strength).items():
                setattr(row, name, value)
            # Set even if every value came out the same, or it stays outdated.
            row.updated_at = func.now()
            yield IngestResult(plot.id, source, True)

    async def remeasure_changed_plots(self) -> AsyncIterator[IngestResult]:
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
        for reading, plot in (await self.session.execute(stmt)).all():
            source = SatelliteSource(reading.source)
            geojson_geom = mapping(to_shape(plot.boundary))
            try:
                values = _measure(source, geojson_geom, reading.acquired_at.astimezone(UTC).date())
            except sentinel_hub_client.SatelliteProviderError as e:
                yield _provider_error(plot, source, e)
                continue
            if values is None:
                yield IngestResult(plot.id, source, False, "no_usable_image")
                continue
            for name, value in values.items():
                setattr(reading, name, value)
            # Set even if every value came out the same, or it stays outdated.
            reading.updated_at = func.now()
            yield IngestResult(plot.id, source, True)
