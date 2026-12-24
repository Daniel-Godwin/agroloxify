"""Dividing a plot into sections, and which divisions are refused."""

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
from app.domains.plots.schemas import SplitRequest
from app.domains.plots.service import PlotService

WEST, EAST = box(11.88, 9.54, 11.881, 9.542), box(11.881, 9.54, 11.883, 9.542)


class FakeSession:
    """Answers the area query, and whether the plot has sections already."""

    def __init__(self, *, divided: bool) -> None:
        self.divided = divided

    async def execute(self, _stmt) -> SimpleNamespace:
        return SimpleNamespace(
            scalar_one=lambda: 2.0, first=lambda: (uuid4(),) if self.divided else None
        )

    def add(self, _row) -> None:
        pass

    async def flush(self) -> None:
        pass


async def _split(monkeypatch, *outlines, divided: bool = False, part_of_id=None):
    whole = SimpleNamespace(
        id=uuid4(), crop="rice", boundary=from_shape(box(11.88, 9.54, 11.883, 9.542), srid=4326),
        boundary_is_approximate=True, part_of_id=part_of_id,
    )

    async def get(self, *, plot_id, farm_id, lock=False):
        return whole

    monkeypatch.setattr(PlotService, "get", get)
    request = SplitRequest(
        sections=[{"name": f"Part {i}", "boundary": mapping(o)} for i, o in enumerate(outlines)]
    )
    saved = await PlotService(FakeSession(divided=divided)).split(  # type: ignore[arg-type]
        plot_id=whole.id, farm_id=uuid4(), sections=request.sections
    )
    assert {s.part_of_id for s in saved} == {whole.id}
    return saved


async def test_sections_take_over_the_crop_and_the_approximate_mark(monkeypatch) -> None:
    saved = await _split(monkeypatch, WEST, EAST)
    assert [(s.name, s.crop, s.boundary_is_approximate) for s in saved] == [
        ("Part 0", "rice", True), ("Part 1", "rice", True),
    ]


@pytest.mark.parametrize(
    ("outlines", "options", "message"),
    [
        ((WEST, WEST), {}, "overlap"),
        ((WEST, box(11.8815, 9.54, 11.883, 9.542)), {}, "fill the whole plot"),
        ((WEST, box(11.881, 9.54, 11.884, 9.542)), {}, "inside the plot"),
        ((WEST, EAST), {"divided": True}, "already divided"),
        ((WEST, EAST), {"part_of_id": uuid4()}, "sections of its own"),
    ],
)
async def test_divisions_that_make_no_sense_are_refused(
    monkeypatch, outlines, options, message
) -> None:
    with pytest.raises(ValidationError, match=message):
        await _split(monkeypatch, *outlines, **options)
