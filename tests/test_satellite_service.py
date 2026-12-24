"""Ingest rules: date by image, store each image once, prefer the newest."""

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
from app.domains.satellite.service import SatelliteIngestService

RUN_DAY = date(2026, 12, 6)


class FakeSession:
    """Remembers added rows and answers the service's one lookup query."""

    def __init__(self) -> None:
        self.rows: list = []

    def add(self, row: object) -> None:
        self.rows.append(row)

    async def execute(self, stmt) -> SimpleNamespace:
        wanted = stmt.compile().params
        key = (wanted["plot_id_1"], wanted["source_1"], wanted["acquired_at_1"])
        hit = next((r for r in self.rows if (r.plot_id, r.source, r.acquired_at) == key), None)
        return SimpleNamespace(first=lambda: hit)


@pytest.fixture
def plot() -> SimpleNamespace:
    boundary = from_shape(box(12.0, 9.0, 12.01, 9.01), srid=4326)
    return SimpleNamespace(id=uuid4(), farm_id=uuid4(), boundary=boundary)


def _optical(day: date) -> client.OpticalBands:
    band = np.full((2, 2), 0.3, np.float32)
    return client.OpticalBands(
        blue=band, green=band, red=band, nir=band * 2, swir1=band,
        cloud_mask=np.zeros((2, 2), bool), cloud_pct=0.0, acquired_on=day,
    )


def _setup(monkeypatch, *, s2_days=(), cloudy=(), s1_days=()) -> list[date]:
    downloads: list[date] = []

    def fetch_s2(geom, *, on_day):
        downloads.append(on_day)
        return None if on_day in cloudy else _optical(on_day)

    def fetch_s1(geom, *, on_day):
        band = np.full((2, 2), 0.1, np.float32)
        return client.RadarBands(vh=band, vv=band, acquired_on=on_day)

    monkeypatch.setattr(client, "find_sentinel2_days", lambda g, **kw: list(s2_days))
    monkeypatch.setattr(client, "find_sentinel1_days", lambda g, **kw: list(s1_days))
    monkeypatch.setattr(client, "fetch_sentinel2_bands", fetch_s2)
    monkeypatch.setattr(client, "fetch_sentinel1_bands", fetch_s1)
    return downloads


async def test_same_image_is_stored_once_under_its_own_date(monkeypatch, plot) -> None:
    downloads = _setup(monkeypatch, s2_days=[date(2026, 12, 4)])
    session = FakeSession()
    service = SatelliteIngestService(session)

    first = await service.ingest_plot(plot, on_date=RUN_DAY)
    second = await service.ingest_plot(plot, on_date=date(2026, 12, 7))

    assert first.written and not second.written
    assert second.reason == "already_stored"
    assert [r.acquired_at for r in session.rows] == [datetime(2026, 12, 4, tzinfo=UTC)]
    assert downloads == [date(2026, 12, 4)]


async def test_cloudy_newest_image_falls_back_to_the_one_before(monkeypatch, plot) -> None:
    _setup(
        monkeypatch,
        s2_days=[date(2026, 12, 6), date(2026, 12, 4)],
        cloudy=[date(2026, 12, 6)],
    )
    session = FakeSession()
    await SatelliteIngestService(session).ingest_plot(plot, on_date=RUN_DAY)
    assert session.rows[0].acquired_at == datetime(2026, 12, 4, tzinfo=UTC)


async def test_radar_is_used_when_no_optical_image_exists(monkeypatch, plot) -> None:
    _setup(monkeypatch, s1_days=[date(2026, 11, 30)])
    session = FakeSession()
    result = await SatelliteIngestService(session).ingest_plot(plot, on_date=RUN_DAY)
    assert result.written and result.source == "S1"
    assert session.rows[0].acquired_at == datetime(2026, 11, 30, tzinfo=UTC)


async def test_provider_failure_is_reported_as_such(monkeypatch, plot) -> None:
    _setup(monkeypatch)

    def refuse(geom, **kw):
        raise client.SatelliteProviderError("401")

    monkeypatch.setattr(client, "find_sentinel2_days", refuse)
    session = FakeSession()
    result = await SatelliteIngestService(session).ingest_plot(plot, on_date=RUN_DAY)
    assert not result.written and result.reason == "provider_error"
    assert session.rows == []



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
    results = await SatelliteIngestService(
        OutdatedSession([(r, plot) for r in readings])
    ).remeasure_changed_plots()

    assert [r.written for r in results] == [True, False, True]
    assert downloads == [clear, cloudy]
    optical, still_old, radar = readings
    assert optical.ndvi_mean == pytest.approx(1 / 3) and optical.updated_at != "before"
    assert still_old.ndvi_mean == 0.99 and still_old.updated_at == "before"
    assert radar.rvi_mean != 9.0 and radar.updated_at != "before"
