"""Sentinel Hub client tests. The network call is replaced; decoding is real."""

from __future__ import annotations

import io
import os
import tarfile
from datetime import UTC, date, datetime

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
from sentinelhub import SentinelHubRequest, SHConfig
from sentinelhub.decoding import decode_tar

from app.domains.satellite import indices, sentinel_hub_client

PLOT = {
    "type": "Polygon",
    "coordinates": [[[12.0, 9.0], [12.01, 9.0], [12.01, 9.01], [12.0, 9.01], [12.0, 9.0]]],
}
DAY = date(2026, 12, 4)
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

    s2 = sentinel_hub_client.fetch_sentinel2_bands(PLOT, on_day=DAY)
    assert s2 is not None
    assert s2.acquired_on == DAY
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

    got = sentinel_hub_client.fetch_sentinel2_bands(PLOT, on_day=DAY, max_cloud_pct=30)
    assert got is None


def test_s2_returns_none_when_no_pixel_has_data(monkeypatch: pytest.MonkeyPatch) -> None:
    nothing = np.zeros((32, 32), dtype=bool)
    _reply_with(monkeypatch, _s2_response(inside=nothing, scl_inside=np.zeros((32, 32))))
    assert sentinel_hub_client.fetch_sentinel2_bands(PLOT, on_day=DAY) is None


def test_s1_blanks_pixels_outside_the_plot(monkeypatch: pytest.MonkeyPatch) -> None:
    inside = _half_plot()
    _reply_with(
        monkeypatch,
        np.where(inside[..., None], np.array([0.05, 0.15, 1.0]), 0).astype(np.float32),
    )
    s1 = sentinel_hub_client.fetch_sentinel1_bands(PLOT, on_day=DAY)
    assert s1 is not None
    assert np.isnan(s1.vh[~inside]).all()
    assert indices.compute_radar(vh=s1.vh, vv=s1.vv)["rvi_mean"] == pytest.approx(1.0, abs=1e-3)


@pytest.mark.parametrize(
    "provider,base_url,token_host",
    [
        ("planet", "https://services.sentinel-hub.com", "services.sentinel-hub.com"),
        (
            "copernicus",
            "https://sh.dataspace.copernicus.eu",
            "identity.dataspace.copernicus.eu",
        ),
    ],
)
def test_both_providers_use_their_own_service(
    monkeypatch: pytest.MonkeyPatch, provider: str, base_url: str, token_host: str
) -> None:
    monkeypatch.setattr(sentinel_hub_client.settings, "sh_provider", provider)
    seen: list[tuple[str, SHConfig]] = []

    def fake_get_data(self: SentinelHubRequest, **kw: object) -> list:
        seen.append((self.download_list[0].url, self.config))
        return []

    monkeypatch.setattr(SentinelHubRequest, "get_data", fake_get_data)
    sentinel_hub_client.fetch_sentinel2_bands(PLOT, on_day=DAY)
    sentinel_hub_client.fetch_sentinel1_bands(PLOT, on_day=DAY)

    assert len(seen) == 2
    for url, config in seen:
        assert url.startswith(base_url)
        assert token_host in config.sh_token_url


def _catalog_returns(monkeypatch: pytest.MonkeyPatch, result: object) -> list[dict]:
    payloads: list[dict] = []

    def fake_post(self: object, url: str, post_values: dict, **kw: object) -> dict:
        payloads.append({"url": url, **post_values})
        if isinstance(result, Exception):
            raise result
        features = [{"properties": {"datetime": ts}} for ts in result]
        return {"features": features, "context": {}}

    monkeypatch.setattr("sentinelhub.SentinelHubDownloadClient.get_json_dict", fake_post)
    return payloads


def test_image_search_returns_each_day_once_newest_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sentinel_hub_client.settings, "sh_provider", "copernicus")
    payloads = _catalog_returns(
        monkeypatch,
        ["2026-12-01T09:50:11Z", "2026-12-04T09:50:20Z", "2026-12-04T09:50:05Z"],
    )
    days = sentinel_hub_client.find_sentinel2_days(
        PLOT, start=date(2026, 12, 1), end=date(2026, 12, 6)
    )
    assert days == [date(2026, 12, 4), date(2026, 12, 1)]
    assert payloads[0]["url"].startswith("https://sh.dataspace.copernicus.eu")
    assert payloads[0]["collections"] == ["sentinel-2-l2a"]
    assert payloads[0]["filter"] == "eo:cloud_cover <= 30"


def test_a_refused_request_is_not_reported_as_no_image(monkeypatch: pytest.MonkeyPatch) -> None:
    _catalog_returns(monkeypatch, RuntimeError("401 invalid client"))
    with pytest.raises(sentinel_hub_client.SatelliteProviderError):
        sentinel_hub_client.find_radar_passes(PLOT, start=DAY, end=DAY)


def test_slices_of_one_radar_pass_count_once(monkeypatch: pytest.MonkeyPatch) -> None:
    _catalog_returns(
        monkeypatch,
        ["2026-06-27T17:28:58Z", "2026-06-27T17:21:30Z", "2026-06-27T17:21:05Z"],
    )
    assert sentinel_hub_client.find_radar_passes(PLOT, start=DAY, end=DAY) == [
        datetime(2026, 6, 27, 17, 21, 5, tzinfo=UTC),
        datetime(2026, 6, 27, 17, 28, 58, tzinfo=UTC),
    ]


def test_radar_strength_separates_the_plot_from_its_surroundings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict = {}

    def fake_get_data(self: SentinelHubRequest, **kw: object) -> list:
        request = self.download_list[0].post_values
        bounds, output = request["input"], request["output"]
        west, south, east, north = bounds["bounds"]["bbox"]
        width, height = output["width"], output["height"]
        seen.update(data=bounds["data"][0], size=(width, height))
        x = west + (np.arange(width) + 0.5) * (east - west) / width
        y = north - (np.arange(height) + 0.5) * (north - south) / height
        lon, lat = np.meshgrid(x, y)
        plot = (lon > 12.0) & (lon < 12.01) & (lat > 9.0) & (lat < 9.01)
        near = (lon > 11.9994) & (lon < 12.0106) & (lat > 8.9994) & (lat < 9.0106)
        vh = np.where(plot, 0.02, np.where(near, 9.0, 0.1))  # the strip between is ignored
        vh = np.where(plot & (lon > 12.005), 0, vh)  # returns too weak to tell from noise
        return [np.stack([vh, vh * 10, np.ones_like(vh)], axis=-1).astype(np.float32)]

    monkeypatch.setattr(SentinelHubRequest, "get_data", fake_get_data)
    got = sentinel_hub_client.fetch_radar_strength(
        PLOT, acquired_at=datetime(2026, 6, 27, 17, 21, 5, tzinfo=UTC)
    )
    assert got is not None
    assert (got.vh_db, got.vv_db) == pytest.approx((-20, -10), abs=0.05)
    assert (got.around_vh_db, got.around_vv_db) == pytest.approx((-10, 0), abs=0.01)
    # 1.1 km of plot and 700 m on each side, at 10 m a pixel.
    assert seen["size"] == pytest.approx((250, 251), abs=3)
    window = seen["data"]["dataFilter"]["timeRange"]
    assert window == {"from": "2026-06-27T17:19:05Z", "to": "2026-06-27T17:23:05Z"}
    assert seen["data"]["processing"] == {"backCoeff": "GAMMA0_ELLIPSOID", "orthorectify": True}
