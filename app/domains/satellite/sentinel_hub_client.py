"""Sentinel Hub Process API client for pulling raster data per plot polygon.

We use `sentinelhub-py`, but wrap it behind a small interface so the underlying
provider can be swapped (Google Earth Engine, direct Copernicus Open Access
Hub, Planet Labs) without touching the ingest worker.

Use it in two steps:
    1. `find_sentinel2_days` -> days the satellite imaged the plot, newest first.
       `find_radar_passes` -> times of the Sentinel-1 passes, oldest first.
    2. `fetch_sentinel2_bands` / `fetch_radar_strength` -> one such image.

Asking for one known image at a time is what lets each reading carry the date its
image was taken. The fetch functions return `None` when that day has no usable
pixels over the plot. `SatelliteProviderError` means the service could not be
reached or refused the request, which is not the same as having no image.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from math import cos, log10, radians

import numpy as np
import numpy.typing as npt
from sentinelhub import (
    BBox,
    CRS,
    DataCollection,
    Geometry,
    MimeType,
    SentinelHubCatalog,
    SentinelHubRequest,
    SHConfig,
)
from shapely import contains_xy
from shapely.affinity import scale
from shapely.geometry import shape

from app.core.config import settings
from app.core.logging import log

FloatArray = npt.NDArray[np.floating]


@dataclass(frozen=True)
class OpticalBands:
    """One Sentinel-2 acquisition. Pixels outside the plot polygon are NaN."""

    blue: FloatArray
    green: FloatArray
    red: FloatArray
    nir: FloatArray
    swir1: FloatArray
    cloud_mask: FloatArray  # bool array, True where cloud/shadow
    cloud_pct: float
    acquired_on: date


@dataclass(frozen=True)
class RadarBands:
    """One Sentinel-1 acquisition. Pixels outside the plot polygon are NaN."""

    vh: FloatArray
    vv: FloatArray
    acquired_on: date


@dataclass(frozen=True)
class RadarStrength:
    """Mean backscatter of one Sentinel-1 pass, in decibels."""

    vh_db: float
    vv_db: float
    around_vh_db: float
    around_vv_db: float


class SatelliteProviderError(Exception):
    """The satellite service could not be reached or refused the request."""


# provider -> (base URL, token URL)
_ENDPOINTS = {
    "planet": (
        "https://services.sentinel-hub.com",
        "https://services.sentinel-hub.com/auth/realms/main/protocol/openid-connect/token",
    ),
    "copernicus": (
        "https://sh.dataspace.copernicus.eu",
        "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token",
    ),
}


def _sh_config() -> SHConfig:
    cfg = SHConfig()
    cfg.sh_base_url, cfg.sh_token_url = _ENDPOINTS[settings.sh_provider]
    cfg.sh_client_id = settings.sh_client_id
    cfg.sh_client_secret = settings.sh_client_secret
    return cfg


def _collection(base: DataCollection, config: SHConfig) -> DataCollection:
    """Point a built-in collection at the configured service.

    The built-in definitions carry Planet's URL, which would override the config.
    """
    if base.service_url == config.sh_base_url:
        return base
    return base.define_from(f"{base.name}_{settings.sh_provider}", service_url=config.sh_base_url)


# Sentinel-2 evalscript: return B02, B03, B04, B08, B11, SCL, dataMask for a plot.
# Units are left at each band's default (reflectance for B*, DN for SCL), because
# SCL is only available as DN.
# dataMask: 1 = usable pixel, 0 = no data or outside the plot polygon.
# SCL (Scene Classification Layer): 3 = shadow, 8-9-10 = cloud, 11 = snow.
_S2_EVALSCRIPT = """
//VERSION=3
function setup() {
  return {
    input: [{ bands: ["B02", "B03", "B04", "B08", "B11", "SCL", "dataMask"] }],
    output: [
      { id: "bands", bands: 5, sampleType: "FLOAT32" },
      { id: "scl", bands: 1, sampleType: "UINT8" },
      { id: "mask", bands: 1, sampleType: "UINT8" }
    ],
    mosaicking: "SIMPLE"
  };
}
function evaluatePixel(s) {
  return {
    bands: [s.B02, s.B03, s.B04, s.B08, s.B11],
    scl: [s.SCL],
    mask: [s.dataMask]
  };
}
"""

# Sentinel-1 evalscript: return VH and VV as linear power (not dB), plus dataMask.
_S1_EVALSCRIPT = """
//VERSION=3
function setup() {
  return {
    input: [{ bands: ["VH", "VV", "dataMask"] }],
    output: { bands: 3, sampleType: "FLOAT32" },
    mosaicking: "SIMPLE"
  };
}
function evaluatePixel(s) {
  return [s.VH, s.VV, s.dataMask];
}
"""


# Slices of one Sentinel-1 pass are seconds apart. Separate passes are minutes apart.
_SAME_PASS = timedelta(minutes=2)

# Surroundings of a plot: from 100 m outside its edge to about 700 m around it.
_AROUND_FROM_M = 100.0
_AROUND_TO_M = 700.0
_METRES_PER_DEGREE = 111_320.0


def _geojson_to_sh_geometry(geojson_geom: dict) -> Geometry:
    """Convert a GeoJSON polygon dict to a Sentinel Hub Geometry (WGS84)."""
    shapely_geom = shape(geojson_geom)
    return Geometry(geometry=shapely_geom, crs=CRS.WGS84)


def _pixel_resolution_for(geojson_geom: dict, target_meters: float = 10.0) -> tuple[int, int]:
    """Compute a raster size that yields ~10 m ground resolution over the plot."""
    from pyproj import Transformer

    shapely_geom = shape(geojson_geom)
    minx, miny, maxx, maxy = shapely_geom.bounds
    # Rough equirectangular meters conversion, good enough for sizing
    tr = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    (x1, y1) = tr.transform(minx, miny)
    (x2, y2) = tr.transform(maxx, maxy)
    width_m = abs(x2 - x1)
    height_m = abs(y2 - y1)
    w = max(int(round(width_m / target_meters)), 32)
    h = max(int(round(height_m / target_meters)), 32)
    # Cap to protect the API budget
    return (min(w, 2500), min(h, 2500))


def _nan_outside(bands: FloatArray, valid: npt.NDArray[np.bool_]) -> FloatArray:
    """Blank out pixels with no data or outside the plot.

    Sentinel Hub fills those with 0. EVI and SAVI have a constant in their
    denominator, so a 0 pixel would score 0 and drag the plot mean down.
    """
    return np.where(valid[..., np.newaxis], bands, np.nan).astype(np.float32)


def _find_days(
    collection: DataCollection,
    geojson_geom: dict,
    *,
    start: date,
    end: date,
    query: str | None = None,
) -> list[date]:
    """UTC days in [start, end] with an image touching the plot, newest first."""
    timestamps = _search(collection, geojson_geom, start=start, end=end, query=query)
    # Neighbouring tiles of one pass come back as separate results.
    return sorted({ts.date() for ts in timestamps}, reverse=True)


def _search(
    collection: DataCollection,
    geojson_geom: dict,
    *,
    start: date,
    end: date,
    query: str | None = None,
) -> list[datetime]:
    """When each image in [start, end] that touches the plot was taken, in UTC."""
    config = _sh_config()
    try:
        found = SentinelHubCatalog(config=config).search(
            _collection(collection, config),
            geometry=_geojson_to_sh_geometry(geojson_geom),
            time=(start.isoformat(), end.isoformat()),
            filter=query,
            fields={"include": ["properties.datetime"], "exclude": []},
        )
        return [ts.astimezone(UTC) for ts in found.get_timestamps()]
    except Exception as e:
        raise SatelliteProviderError(f"Image search failed: {e}") from e


def find_sentinel2_days(
    geojson_geom: dict, *, start: date, end: date, max_cloud_pct: int | None = None
) -> list[date]:
    """Days with a Sentinel-2 image whose overall cloud cover is acceptable."""
    max_cloud_pct = max_cloud_pct or settings.cloud_cover_max_pct
    return _find_days(
        DataCollection.SENTINEL2_L2A,
        geojson_geom,
        start=start,
        end=end,
        query=f"eo:cloud_cover <= {max_cloud_pct}",
    )


def find_radar_passes(geojson_geom: dict, *, start: date, end: date) -> list[datetime]:
    """Times (UTC) of the Sentinel-1 passes over the plot, oldest first."""
    timestamps = _search(DataCollection.SENTINEL1_IW, geojson_geom, start=start, end=end)
    passes: list[datetime] = []
    for ts in sorted(timestamps):
        # One pass arrives in slices, a few seconds apart.
        if not passes or ts - passes[-1] > _SAME_PASS:
            passes.append(ts)
    return passes


def fetch_sentinel2_bands(
    geojson_geom: dict, *, on_day: date, max_cloud_pct: int | None = None
) -> OpticalBands | None:
    """Request the Sentinel-2 image taken on `on_day`, clipped to the polygon.

    Returns None if it has no data over the plot, or if cloud over the plot
    exceeds `max_cloud_pct` (default: settings.cloud_cover_max_pct).
    """
    max_cloud_pct = max_cloud_pct or settings.cloud_cover_max_pct
    sh_geom = _geojson_to_sh_geometry(geojson_geom)
    width, height = _pixel_resolution_for(geojson_geom)
    config = _sh_config()

    req = SentinelHubRequest(
        evalscript=_S2_EVALSCRIPT,
        input_data=[
            SentinelHubRequest.input_data(
                data_collection=_collection(DataCollection.SENTINEL2_L2A, config),
                time_interval=(on_day.isoformat(), on_day.isoformat()),
                mosaicking_order="leastCC",
                maxcc=max_cloud_pct / 100.0,
            )
        ],
        responses=[
            SentinelHubRequest.output_response("bands", MimeType.TIFF),
            SentinelHubRequest.output_response("scl", MimeType.TIFF),
            SentinelHubRequest.output_response("mask", MimeType.TIFF),
        ],
        bbox=sh_geom.bbox,
        geometry=sh_geom,
        size=(width, height),
        config=config,
    )

    try:
        outputs = req.get_data()
    except Exception as e:
        raise SatelliteProviderError(f"Sentinel-2 download failed: {e}") from e

    if not outputs:
        return None

    # Several outputs arrive as one tar, decoded to {"<output id>.tif": array}.
    files = outputs[0]
    valid = files["mask.tif"].squeeze() == 1
    if not valid.any():
        return None

    bands_stack = _nan_outside(files["bands.tif"], valid)  # (H, W, 5)
    blue = bands_stack[..., 0]
    green = bands_stack[..., 1]
    red = bands_stack[..., 2]
    nir = bands_stack[..., 3]
    swir1 = bands_stack[..., 4]

    # Cloud share is measured over the plot itself, not its bounding box.
    cloud_mask = np.isin(files["scl.tif"].squeeze(), (3, 8, 9, 10, 11)) & valid
    cloud_pct = float(cloud_mask.sum() / valid.sum() * 100.0)
    if cloud_pct > max_cloud_pct:
        log.info("sentinel2.too_cloudy", cloud_pct=cloud_pct)
        return None

    return OpticalBands(
        blue=blue,
        green=green,
        red=red,
        nir=nir,
        swir1=swir1,
        cloud_mask=cloud_mask,
        cloud_pct=cloud_pct,
        acquired_on=on_day,
    )


def fetch_sentinel1_bands(geojson_geom: dict, *, on_day: date) -> RadarBands | None:
    """The Sentinel-1 image taken on `on_day`. Only used to measure older radar
    index readings again; new passes are stored with `fetch_radar_strength`."""
    sh_geom = _geojson_to_sh_geometry(geojson_geom)
    width, height = _pixel_resolution_for(geojson_geom)
    config = _sh_config()

    req = SentinelHubRequest(
        evalscript=_S1_EVALSCRIPT,
        input_data=[
            SentinelHubRequest.input_data(
                data_collection=_collection(DataCollection.SENTINEL1_IW, config),
                time_interval=(on_day.isoformat(), on_day.isoformat()),
                mosaicking_order="mostRecent",
            )
        ],
        responses=[SentinelHubRequest.output_response("default", MimeType.TIFF)],
        bbox=sh_geom.bbox,
        geometry=sh_geom,
        size=(width, height),
        config=config,
    )

    try:
        outputs = req.get_data()
    except Exception as e:
        raise SatelliteProviderError(f"Sentinel-1 download failed: {e}") from e

    if not outputs:
        return None

    stack = outputs[0]
    valid = stack[..., 2] == 1
    if not valid.any():
        return None

    bands_stack = _nan_outside(stack[..., :2], valid)
    vh = bands_stack[..., 0]
    vv = bands_stack[..., 1]
    return RadarBands(vh=vh, vv=vv, acquired_on=on_day)


def fetch_radar_strength(geojson_geom: dict, *, acquired_at: datetime) -> RadarStrength | None:
    """Mean strength of one Sentinel-1 pass over the plot and the land around it.

    Returns None unless the pass covers the whole plot and most of that land.
    """
    config = _sh_config()
    # Metres, near enough: shrink longitudes so that both axes have one scale.
    outline = shape(geojson_geom)
    squeeze = cos(radians(outline.centroid.y))
    plot = scale(outline, xfact=squeeze, yfact=1.0, origin=(0, 0))
    metre = 1 / _METRES_PER_DEGREE
    west, south, east, north = plot.buffer(_AROUND_TO_M * metre).bounds
    width = min(round((east - west) / (10 * metre)), 2500)
    height = min(round((north - south) / (10 * metre)), 2500)

    req = SentinelHubRequest(
        evalscript=_S1_EVALSCRIPT,
        input_data=[
            SentinelHubRequest.input_data(
                data_collection=_collection(DataCollection.SENTINEL1_IW, config),
                time_interval=(acquired_at - _SAME_PASS, acquired_at + _SAME_PASS),
                mosaicking_order="mostRecent",
                other_args={
                    "processing": {"backCoeff": "GAMMA0_ELLIPSOID", "orthorectify": True}
                },
            )
        ],
        responses=[SentinelHubRequest.output_response("default", MimeType.TIFF)],
        bbox=BBox((west / squeeze, south, east / squeeze, north), CRS.WGS84),
        size=(width, height),
        config=config,
    )
    try:
        outputs = req.get_data()
    except Exception as e:
        raise SatelliteProviderError(f"Sentinel-1 download failed: {e}") from e
    if not outputs:
        return None

    stack = outputs[0]
    xs = west + (np.arange(width) + 0.5) * (east - west) / width
    ys = north - (np.arange(height) + 0.5) * (north - south) / height
    x, y = np.meshgrid(xs, ys)
    inside = contains_xy(plot, x, y)
    around = ~contains_xy(plot.buffer(_AROUND_FROM_M * metre), x, y)
    # A pixel can be exactly 0: noise removal does that to very weak returns, such
    # as freshly cut land. Those count, or a cut would hide its own passes.
    valid = stack[..., 2] == 1
    if not inside.any() or valid[inside].mean() < 0.95 or valid[around].mean() < 0.5:
        return None

    def decibels(band: int, where: npt.NDArray[np.bool_]) -> float:
        power = float(stack[..., band][where & valid].mean())
        return 10 * log10(max(power, 1e-5))  # at least -50 dB, far below any land

    return RadarStrength(
        vh_db=decibels(0, inside),
        vv_db=decibels(1, inside),
        around_vh_db=decibels(0, around),
        around_vv_db=decibels(1, around),
    )
