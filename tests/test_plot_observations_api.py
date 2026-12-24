"""Plot outline and satellite readings, over HTTP with the database replaced."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID, uuid4

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

import httpx
import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import box

from app.core.db import get_session
from app.core.exceptions import NotFoundError
from app.core.security import create_access_token
from app.domains.plots.schemas import PlotOut
from app.domains.plots.service import PlotService
from app.domains.satellite.repository import SatelliteRepository
from app.main import app

FARM = uuid4()
PLOT = uuid4()


def _plot(boundary: object) -> SimpleNamespace:
    return SimpleNamespace(
        id=PLOT, farm_id=FARM, name="Main plot", crop="rice", planted_at=None, active=True,
        area_ha=2.5, boundary=boundary, boundary_is_approximate=True,
        boundary_changed_at=datetime(2026, 12, 24, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    "boundary",
    [
        from_shape(box(11.0, 9.0, 11.1, 9.1), srid=4326),
        f"SRID=4326;{box(11.0, 9.0, 11.1, 9.1).wkt}",
    ],
    ids=["loaded row", "just created"],
)
def test_plot_outline_is_returned_as_geojson(boundary: object) -> None:
    out = PlotOut.model_validate(_plot(boundary)).model_dump()
    assert out["boundary"]["type"] == "Polygon"
    ring = out["boundary"]["coordinates"][0]
    assert ring[0] == ring[-1] and len(ring) == 5
    assert out["boundary_is_approximate"] is True


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    async def get(self, *, plot_id: UUID, farm_id: UUID):
        if (plot_id, farm_id) != (PLOT, FARM):
            raise NotFoundError("Plot not found")
        return _plot(None)

    async def rows(self, *, plot_id: UUID, farm_id: UUID):
        return [
            SimpleNamespace(
                id=uuid4(), source="S2", acquired_at=datetime(2026, 12, 23, tzinfo=UTC),
                ndvi_mean=0.52, ndwi_mean=None, ndmi_mean=0.19, evi_mean=0.32,
                savi_mean=None, rvi_mean=None, cloud_pct=0.0,
                updated_at=datetime(2026, 12, day, tzinfo=UTC),
            )
            for day in (23, 25)
        ]

    monkeypatch.setattr(PlotService, "get", get)
    monkeypatch.setattr(SatelliteRepository, "list_for_plot", rows)
    app.dependency_overrides[get_session] = lambda: None
    yield httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


def _auth(farm_id: UUID) -> dict[str, str]:
    token = create_access_token(user_id=uuid4(), farm_id=farm_id, role="owner")
    return {"Authorization": f"Bearer {token}"}


async def test_owner_reads_their_plot_history(client: httpx.AsyncClient) -> None:
    r = await client.get(f"/api/v1/plots/{PLOT}/observations", headers=_auth(FARM))
    assert r.status_code == 200
    assert r.json()[0]["ndvi_mean"] == 0.52
    assert [o["on_earlier_outline"] for o in r.json()] == [True, False]


async def test_other_farms_and_strangers_are_refused(client: httpx.AsyncClient) -> None:
    url = f"/api/v1/plots/{PLOT}/observations"
    assert (await client.get(url, headers=_auth(uuid4()))).status_code == 404
    assert (await client.get(url)).status_code == 401
