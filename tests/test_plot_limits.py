"""Which outlines are accepted as a plot, before anything is stored."""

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
from shapely.geometry import box, mapping

from app.core.exceptions import ValidationError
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
