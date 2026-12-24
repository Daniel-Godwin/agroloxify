"""Which outlines are accepted as a plot, and what changing one does."""

from __future__ import annotations

import os

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

from types import SimpleNamespace
from uuid import uuid4

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import box, mapping

from app.core.exceptions import ValidationError
from app.domains.plots.schemas import PlotUpdate
from app.domains.plots.service import PlotService


class FakeSession:
    """Answers the PostGIS area query with a fixed number of hectares."""

    def __init__(self, area_ha: float) -> None:
        self.area_ha = area_ha

    async def execute(self, _stmt):
        return SimpleNamespace(scalar_one=lambda: self.area_ha)

    def add(self, _row) -> None:
        pass

    async def flush(self) -> None:
        pass


async def _create(outline, area_ha: float):
    return await PlotService(FakeSession(area_ha)).create_plot(  # type: ignore[arg-type]
        farm_id=uuid4(), name="Main plot", boundary_geojson=mapping(outline)
    )


async def test_an_ordinary_plot_is_accepted() -> None:
    assert (await _create(box(11.88, 9.54, 11.882, 9.542), 2.5)).area_ha == 2.5


@pytest.mark.parametrize(
    ("outline", "area_ha", "message"),
    [
        (box(11.88, 9.54, 11.8801, 9.5401), 0.01, "too small"),
        (box(11.88, 9.54, 11.95, 9.61), 5900, "at most 1,000 hectares"),
        (box(11.0, 9.54, 11.9, 9.5401), 100, "too far apart"),
        (box(200, 9.54, 200.01, 9.55), 100, "longitudes and latitudes"),
    ],
)
async def test_outlines_the_satellite_job_cannot_use_are_refused(
    outline, area_ha: float, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        await _create(outline, area_ha)


OLD = box(11.88, 9.54, 11.882, 9.542)


async def _update(monkeypatch, **changes):
    plot = SimpleNamespace(
        name="Main plot", crop="rice", boundary=from_shape(OLD, srid=4326), area_ha=2.5,
        boundary_is_approximate=True, boundary_changed_at=None,
    )

    async def get(self, *, plot_id, farm_id):
        return plot

    monkeypatch.setattr(PlotService, "get", get)
    await PlotService(FakeSession(4.0)).update(  # type: ignore[arg-type]
        plot_id=uuid4(), farm_id=uuid4(), payload=PlotUpdate(**changes)
    )
    return plot


async def test_moving_a_corner_marks_the_outline_as_changed(monkeypatch) -> None:
    moved = mapping(box(11.88, 9.54, 11.883, 9.542))
    plot = await _update(monkeypatch, boundary=moved, boundary_is_approximate=False)
    assert plot.area_ha == 4.0
    assert plot.boundary_changed_at is not None
    assert plot.boundary_is_approximate is False
    assert plot.crop == "rice"  # not sent, so not touched


async def test_saving_the_same_outline_keeps_readings_current(monkeypatch) -> None:
    plot = await _update(monkeypatch, name="North", crop=None, boundary=mapping(OLD))
    assert (plot.name, plot.crop) == ("North", None)
    assert plot.boundary_changed_at is None and plot.area_ha == 2.5


@pytest.mark.parametrize(
    ("section", "whole_is_a_section", "error"),
    [
        (box(11.88, 9.541, 11.882, 9.54201), False, None),  # 1 m over the edge is rounding
        (box(11.88, 9.541, 11.882, 9.543), False, "inside the plot"),
        (box(11.88, 9.541, 11.882, 9.542), True, "sections of its own"),
    ],
)
async def test_a_section_lies_inside_a_whole_plot(
    monkeypatch, section, whole_is_a_section: bool, error: str | None
) -> None:
    whole = SimpleNamespace(
        id=uuid4(), boundary=from_shape(OLD, srid=4326),
        part_of_id=uuid4() if whole_is_a_section else None,
    )

    async def get(self, *, plot_id, farm_id):
        assert plot_id == whole.id
        return whole

    monkeypatch.setattr(PlotService, "get", get)
    creating = PlotService(FakeSession(1.2)).create_plot(  # type: ignore[arg-type]
        farm_id=uuid4(), name="North", boundary_geojson=mapping(section), part_of_id=whole.id
    )
    if error is None:
        assert (await creating).part_of_id == whole.id
    else:
        with pytest.raises(ValidationError, match=error):
            await creating
