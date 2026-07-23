"""Vegetation and moisture indices.

All functions accept numpy arrays (one array per band) and return a numpy array
of the same shape. NaN is used for pixels the caller wants excluded (clouds,
water, masked). Downstream code takes np.nanmean over the plot polygon.

Sentinel-2 band mapping used throughout:
    B02 = Blue    (490 nm)
    B03 = Green   (560 nm)
    B04 = Red     (665 nm)
    B08 = NIR     (842 nm)
    B11 = SWIR1  (1610 nm)
    B12 = SWIR2  (2190 nm)
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.floating]

# Small epsilon prevents div-by-zero without materially shifting results.
_EPS = 1e-6


def _safe_divide(num: FloatArray, den: FloatArray) -> FloatArray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.abs(den) < _EPS, np.nan, num / den)


def ndvi(nir: FloatArray, red: FloatArray) -> FloatArray:
    """Normalized Difference Vegetation Index. Range [-1, 1]."""
    return _safe_divide(nir - red, nir + red)


def ndwi(green: FloatArray, nir: FloatArray) -> FloatArray:
    """Normalized Difference Water Index (McFeeters, 1996). Detects water bodies
    and, at higher values, waterlogging or irrigation. Range [-1, 1]."""
    return _safe_divide(green - nir, green + nir)


def ndmi(nir: FloatArray, swir1: FloatArray) -> FloatArray:
    """Normalized Difference Moisture Index. Early drought stress indicator.
    Range [-1, 1]."""
    return _safe_divide(nir - swir1, nir + swir1)


def evi(nir: FloatArray, red: FloatArray, blue: FloatArray) -> FloatArray:
    """Enhanced Vegetation Index. Better than NDVI in dense canopies. Range [-1, 1]."""
    denom = nir + 6.0 * red - 7.5 * blue + 1.0
    return 2.5 * _safe_divide(nir - red, denom)


def savi(nir: FloatArray, red: FloatArray, L: float = 0.5) -> FloatArray:
    """Soil-Adjusted Vegetation Index. Better than NDVI on sparse or early-stage
    canopies. L = 0.5 is standard for intermediate cover. Range [-1, 1]."""
    return (1.0 + L) * _safe_divide(nir - red, nir + red + L)


def rvi(vh: FloatArray, vv: FloatArray) -> FloatArray:
    """Radar Vegetation Index (Sentinel-1). Cloud-penetrating vegetation proxy.
    Used as the fallback during heavy cloud cover.

    RVI = 4 * VH / (VV + VH), with VH and VV as linear-power (not dB) values.
    Range roughly [0, 1.5] over land; higher = more vegetation volume scattering.
    Values above ~1.0 typically indicate mature or dense canopy.
    """
    return _safe_divide(4.0 * vh, vv + vh)


def compute_all_optical(
    *,
    blue: FloatArray,
    green: FloatArray,
    red: FloatArray,
    nir: FloatArray,
    swir1: FloatArray,
    cloud_mask: FloatArray | None = None,
) -> dict[str, float]:
    """Compute NDVI, NDWI, NDMI, EVI, SAVI on a stack of Sentinel-2 bands.

    `cloud_mask` is a boolean array where True = cloud (excluded from the mean).
    Returns per-plot means (float, possibly NaN if the whole plot is masked).
    """
    if cloud_mask is not None:
        blue = np.where(cloud_mask, np.nan, blue)
        green = np.where(cloud_mask, np.nan, green)
        red = np.where(cloud_mask, np.nan, red)
        nir = np.where(cloud_mask, np.nan, nir)
        swir1 = np.where(cloud_mask, np.nan, swir1)

    return {
        "ndvi_mean": float(np.nanmean(ndvi(nir, red))),
        "ndwi_mean": float(np.nanmean(ndwi(green, nir))),
        "ndmi_mean": float(np.nanmean(ndmi(nir, swir1))),
        "evi_mean": float(np.nanmean(evi(nir, red, blue))),
        "savi_mean": float(np.nanmean(savi(nir, red))),
    }


def compute_radar(*, vh: FloatArray, vv: FloatArray) -> dict[str, float]:
    """Compute RVI mean from Sentinel-1 VH and VV linear-power bands."""
    return {"rvi_mean": float(np.nanmean(rvi(vh, vv)))}
