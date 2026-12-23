"""Sentinel Hub client tests. The network call is replaced; decoding is real."""

from __future__ import annotations

import io
import os
import tarfile
from datetime import date

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

import numpy as np
import pytest
import tifffile
from sentinelhub import SentinelHubRequest
from sentinelhub.decoding import decode_tar

from app.domains.satellite import indices, sentinel_hub_client

PLOT = {
    "type": "Polygon",
    "coordinates": [[[12.0, 9.0], [12.01, 9.0], [12.01, 9.01], [12.0, 9.01], [12.0, 9.0]]],
}
START, END = date(2026, 12, 1), date(2026, 12, 6)
VEGETATION = (0.05, 0.08, 0.05, 0.45, 0.20)  # B02, B03, B04, B08, B11


def _s2_response(*, inside: np.ndarray, scl_inside: np.ndarray) -> dict:
    """Build the tar Sentinel Hub sends for multi-output requests, then decode
    it with the library's own decoder. Pixels outside the plot are 0."""
    bands = np.where(inside[..., None], np.array(VEGETATION), 0).astype(np.float32)
    files = {
        "bands.tif": bands,
        "scl.tif": np.where(inside, scl_inside, 0).astype(np.uint8),
        "mask.tif": inside.astype(np.uint8),
    }
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, array in files.items():
            tif = io.BytesIO()
            tifffile.imwrite(tif, array)
            info = tarfile.TarInfo(name)
            info.size = len(tif.getvalue())
            tar.addfile(info, io.BytesIO(tif.getvalue()))
    return decode_tar(buf.getvalue())


def _reply_with(monkeypatch: pytest.MonkeyPatch, response: object) -> None:
    monkeypatch.setattr(SentinelHubRequest, "get_data", lambda self, **kw: [response])


def _half_plot() -> np.ndarray:
    inside = np.zeros((32, 32), dtype=bool)
    inside[:, :16] = True
    return inside


def test_s2_scores_ignore_land_outside_the_plot(monkeypatch: pytest.MonkeyPatch) -> None:
    inside = _half_plot()
    _reply_with(monkeypatch, _s2_response(inside=inside, scl_inside=np.full((32, 32), 4)))

    s2 = sentinel_hub_client.fetch_sentinel2_bands(PLOT, start=START, end=END)
    assert s2 is not None
    result = indices.compute_all_optical(
        blue=s2.blue, green=s2.green, red=s2.red, nir=s2.nir, swir1=s2.swir1,
        cloud_mask=s2.cloud_mask,
    )

    assert result["ndvi_mean"] == pytest.approx(0.8, abs=1e-3)
    assert result["evi_mean"] == pytest.approx(0.7273, abs=1e-3)
    assert result["savi_mean"] == pytest.approx(0.6, abs=1e-3)


def test_s2_cloud_share_is_measured_over_the_plot(monkeypatch: pytest.MonkeyPatch) -> None:
    # Cloud over 40% of the plot is only 20% of the bounding box. Limit is 30%.
    scl = np.full((32, 32), 4)
    scl[:13, :] = 9
    _reply_with(monkeypatch, _s2_response(inside=_half_plot(), scl_inside=scl))

    got = sentinel_hub_client.fetch_sentinel2_bands(PLOT, start=START, end=END, max_cloud_pct=30)
    assert got is None


def test_s2_returns_none_when_no_pixel_has_data(monkeypatch: pytest.MonkeyPatch) -> None:
    nothing = np.zeros((32, 32), dtype=bool)
    _reply_with(monkeypatch, _s2_response(inside=nothing, scl_inside=np.zeros((32, 32))))
    assert sentinel_hub_client.fetch_sentinel2_bands(PLOT, start=START, end=END) is None


def test_s1_blanks_pixels_outside_the_plot(monkeypatch: pytest.MonkeyPatch) -> None:
    inside = _half_plot()
    _reply_with(
        monkeypatch,
        np.where(inside[..., None], np.array([0.05, 0.15, 1.0]), 0).astype(np.float32),
    )
    s1 = sentinel_hub_client.fetch_sentinel1_bands(PLOT, start=START, end=END)
    assert s1 is not None
    assert np.isnan(s1.vh[~inside]).all()
    assert indices.compute_radar(vh=s1.vh, vv=s1.vv)["rvi_mean"] == pytest.approx(1.0, abs=1e-3)
