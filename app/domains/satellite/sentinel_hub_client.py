"""Sentinel Hub Process API client for pulling raster data per plot polygon.

We use `sentinelhub-py`, but wrap it behind a small interface so the underlying
provider can be swapped (Google Earth Engine, direct Copernicus Open Access
Hub, Planet Labs) without touching the ingest worker.

Two request methods:
    - `fetch_sentinel2_bands(geometry, time_interval)` -> per-band arrays + cloud mask
    - `fetch_sentinel1_bands(geometry, time_interval)` -> VH, VV arrays

Both return `None` when no cloud-free (or radar) acquisition is available in
the interval, so the caller can decide whether to widen the window or fall back.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import numpy.typing as npt
from sentinelhub import (
    CRS,
    DataCollection,
    Geometry,
    MimeType,
    SentinelHubRequest,
    SHConfig,
)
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
    acquired_at: date


@dataclass(frozen=True)
class RadarBands:
    """One Sentinel-1 acquisition. Pixels outside the plot polygon are NaN."""

    vh: FloatArray
    vv: FloatArray
    acquired_at: date


def _sh_config() -> SHConfig:
    cfg = SHConfig()
    cfg.sh_client_id = settings.sh_client_id
    cfg.sh_client_secret = settings.sh_client_secret
    return cfg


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
    mid_lat = (miny + maxy) / 2.0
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


def fetch_sentinel2_bands(
    geojson_geom: dict,
    *,
    start: date,
    end: date,
    max_cloud_pct: int | None = None,
) -> OpticalBands | None:
    """Request the least-cloudy S2 acquisition in [start, end] over the polygon.

    Returns None if no acquisition is available or if cloud coverage exceeds
    `max_cloud_pct` (default: settings.cloud_cover_max_pct).
    """
    max_cloud_pct = max_cloud_pct or settings.cloud_cover_max_pct
    sh_geom = _geojson_to_sh_geometry(geojson_geom)
    width, height = _pixel_resolution_for(geojson_geom)

    req = SentinelHubRequest(
        evalscript=_S2_EVALSCRIPT,
        input_data=[
            SentinelHubRequest.input_data(
                data_collection=DataCollection.SENTINEL2_L2A,
                time_interval=(start.isoformat(), end.isoformat()),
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
        config=_sh_config(),
    )

    try:
        outputs = req.get_data()
    except Exception as e:  # pragma: no cover — network path
        log.warning("sentinel2.fetch_failed", error=str(e))
        return None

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
        acquired_at=end,  # SH does not expose exact acquisition date in this evalscript
    )


def fetch_sentinel1_bands(
    geojson_geom: dict, *, start: date, end: date
) -> RadarBands | None:
    """Radar fallback. Always returns a result if any S1 acquisition exists."""
    sh_geom = _geojson_to_sh_geometry(geojson_geom)
    width, height = _pixel_resolution_for(geojson_geom)

    req = SentinelHubRequest(
        evalscript=_S1_EVALSCRIPT,
        input_data=[
            SentinelHubRequest.input_data(
                data_collection=DataCollection.SENTINEL1_IW,
                time_interval=(start.isoformat(), end.isoformat()),
                mosaicking_order="mostRecent",
            )
        ],
        responses=[SentinelHubRequest.output_response("default", MimeType.TIFF)],
        bbox=sh_geom.bbox,
        geometry=sh_geom,
        size=(width, height),
        config=_sh_config(),
    )

    try:
        outputs = req.get_data()
    except Exception as e:  # pragma: no cover
        log.warning("sentinel1.fetch_failed", error=str(e))
        return None

    if not outputs:
        return None

    stack = outputs[0]
    valid = stack[..., 2] == 1
    if not valid.any():
        return None

    bands_stack = _nan_outside(stack[..., :2], valid)
    vh = bands_stack[..., 0]
    vv = bands_stack[..., 1]
    return RadarBands(vh=vh, vv=vv, acquired_at=end)
