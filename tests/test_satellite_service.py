"""Ingest rules: date by image, store each image once, keep going after a failure."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime
from types import SimpleNamespace
from uuid import uuid4

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

import numpy as np
import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import box

from app.domains.satellite import sentinel_hub_client as client
from app.domains.satellite.models import RadarPass, SatelliteObservation
from app.domains.satellite.service import SatelliteIngestService

RUN_DAY = date(2026, 12, 6)


class FakeSession:
    """Remembers added rows and answers "what is stored for this plot?"."""

    def __init__(self) -> None:
        self.rows: list = []

    def add(self, row: object) -> None:
        self.rows.append(row)

    def of(self, kind: type) -> list:
        return [r for r in self.rows if isinstance(r, kind)]

    async def execute(self, stmt) -> SimpleNamespace:
        if stmt.column_descriptions[0]["name"] == "acquired_at":
            answer = [r.acquired_at for r in self.of(SatelliteObservation)]
        else:
            answer = self.of(RadarPass)
        return SimpleNamespace(scalars=lambda: ScalarRows(answer))


class ScalarRows(list):
    def all(self) -> list:
        return list(self)


@pytest.fixture
def plot() -> SimpleNamespace:
    boundary = from_shape(box(12.0, 9.0, 12.01, 9.01), srid=4326)
    return SimpleNamespace(
        id=uuid4(), farm_id=uuid4(), boundary=boundary, boundary_changed_at=None
    )


def _optical(day: date) -> client.OpticalBands:
    band = np.full((2, 2), 0.3, np.float32)
    return client.OpticalBands(
        blue=band, green=band, red=band, nir=band * 2, swir1=band,
        cloud_mask=np.zeros((2, 2), bool), cloud_pct=0.0, acquired_on=day,
    )


STRENGTH = client.RadarStrength(vh_db=-14.0, vv_db=-8.0, around_vh_db=-15.0, around_vv_db=-9.0)


def _setup(monkeypatch, *, s2_days=(), cloudy=(), passes=(), broken=()) -> list:
    downloads: list = []

    def fetch_s2(geom, *, on_day):
        downloads.append(on_day)
        if on_day in broken:
            raise client.SatelliteProviderError("timeout")
        return None if on_day in cloudy else _optical(on_day)

    def fetch_s1(geom, *, on_day):
        band = np.full((2, 2), 0.1, np.float32)
        return client.RadarBands(vh=band, vv=band, acquired_on=on_day)

    def fetch_radar(geom, *, acquired_at):
        downloads.append(acquired_at)
        return STRENGTH

    monkeypatch.setattr(client, "find_sentinel2_days", lambda g, **kw: list(s2_days))
    monkeypatch.setattr(client, "find_radar_passes", lambda g, **kw: list(passes))
    monkeypatch.setattr(client, "fetch_sentinel2_bands", fetch_s2)
    monkeypatch.setattr(client, "fetch_sentinel1_bands", fetch_s1)
    monkeypatch.setattr(client, "fetch_radar_strength", fetch_radar)
    return downloads


async def _ingest(session: FakeSession, plot: SimpleNamespace) -> list:
    results = SatelliteIngestService(session).ingest_plot(plot, start=RUN_DAY, end=RUN_DAY)
    return [r async for r in results]


async def test_every_image_is_stored_once_under_its_own_date(monkeypatch, plot) -> None:
    days = [date(2026, 12, 4), date(2026, 11, 29)]
    pass_at = datetime(2026, 12, 3, 17, 21, 5, tzinfo=UTC)
    downloads = _setup(monkeypatch, s2_days=days, passes=[pass_at])
    session = FakeSession()

    assert [r.written for r in await _ingest(session, plot)] == [True, True, True]
    for row in session.of(RadarPass):
        row.updated_at = datetime(2026, 12, 6, tzinfo=UTC)  # the database sets this
    assert await _ingest(session, plot) == []

    assert [r.acquired_at for r in session.of(SatelliteObservation)] == [
        datetime(2026, 12, 4, tzinfo=UTC), datetime(2026, 11, 29, tzinfo=UTC),
    ]
    [stored] = session.of(RadarPass)
    assert (stored.acquired_at, stored.vh_db, stored.around_vv_db) == (pass_at, -14.0, -9.0)
    assert downloads == [*days, pass_at]


async def test_a_cloudy_or_failed_image_does_not_stop_the_others(monkeypatch, plot) -> None:
    cloudy, broken, clear = date(2026, 12, 6), date(2026, 12, 4), date(2026, 12, 1)
    _setup(monkeypatch, s2_days=[cloudy, broken, clear], cloudy=[cloudy], broken=[broken])
    session = FakeSession()
    results = await _ingest(session, plot)
    assert [(r.written, r.reason) for r in results] == [
        (False, "no_usable_image"), (False, "provider_error"), (True, None),
    ]
    assert [r.acquired_at.date() for r in session.rows] == [clear]


async def test_a_failed_optical_search_still_lets_radar_through(monkeypatch, plot) -> None:
    _setup(monkeypatch, passes=[datetime(2026, 12, 3, 17, 21, tzinfo=UTC)])

    def refuse(geom, **kw):
        raise client.SatelliteProviderError("401")

    monkeypatch.setattr(client, "find_sentinel2_days", refuse)
    results = await _ingest(FakeSession(), plot)
    assert [(r.source, r.reason) for r in results] == [("S2", "provider_error"), ("S1", None)]


async def test_old_radar_passes_are_measured_again_on_a_changed_outline(monkeypatch, plot) -> None:
    downloads = _setup(monkeypatch)
    plot.boundary_changed_at = datetime(2026, 12, 5, tzinfo=UTC)
    session = FakeSession()
    session.rows = [
        RadarPass(
            acquired_at=datetime(2026, month, 1, tzinfo=UTC), vh_db=-20.0,
            updated_at=datetime(2026, 12, day, tzinfo=UTC),
        )
        for month, day in [(3, 4), (4, 6)]
    ]
    [result] = await _ingest(session, plot)
    assert result.written and downloads == [datetime(2026, 3, 1, tzinfo=UTC)]
    assert [r.vh_db for r in session.rows] == [-14.0, -20.0]


class OutdatedSession:
    """Answers the "which readings are outdated?" query with fixed rows."""

    def __init__(self, pairs: list) -> None:
        self.pairs = pairs

    async def execute(self, _stmt) -> SimpleNamespace:
        return SimpleNamespace(all=lambda: self.pairs)


async def test_old_readings_are_measured_again_on_a_changed_outline(monkeypatch, plot) -> None:
    clear, cloudy = date(2026, 6, 4), date(2026, 6, 9)
    downloads = _setup(monkeypatch, cloudy=[cloudy])
    readings = [
        SimpleNamespace(
            source=source, acquired_at=datetime(day.year, day.month, day.day, tzinfo=UTC),
            ndvi_mean=0.99, rvi_mean=9.0, updated_at="before",
        )
        for source, day in [("S2", clear), ("S2", cloudy), ("S1", clear)]
    ]
    service = SatelliteIngestService(OutdatedSession([(r, plot) for r in readings]))
    results = [r async for r in service.remeasure_changed_plots()]

    assert [r.written for r in results] == [True, False, True]
    assert downloads == [clear, cloudy]
    optical, still_old, radar = readings
    assert optical.ndvi_mean == pytest.approx(1 / 3) and optical.updated_at != "before"
    assert still_old.ndvi_mean == 0.99 and still_old.updated_at == "before"
    assert radar.rvi_mean != 9.0 and radar.updated_at != "before"
