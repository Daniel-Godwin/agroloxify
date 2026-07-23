"""Unit tests for vegetation and moisture indices.

Reference values are taken from established remote-sensing literature and
sanity-checked against known land cover types.
"""

import numpy as np
import pytest

from app.domains.satellite.indices import (
    compute_all_optical,
    compute_radar,
    evi,
    ndmi,
    ndvi,
    ndwi,
    savi,
)


@pytest.mark.parametrize(
    "nir,red,expected_range",
    [
        # Healthy dense vegetation: NDVI usually 0.6–0.9
        (0.60, 0.08, (0.6, 0.9)),
        # Bare soil: NDVI around 0.05–0.20
        (0.25, 0.22, (-0.05, 0.20)),
        # Open water: NDVI negative
        (0.02, 0.04, (-1.0, 0.0)),
    ],
)
def test_ndvi_ranges_match_land_cover(
    nir: float, red: float, expected_range: tuple[float, float]
) -> None:
    value = float(ndvi(np.array([nir]), np.array([red]))[0])
    lo, hi = expected_range
    assert lo <= value <= hi, f"NDVI {value:.3f} outside expected [{lo}, {hi}]"


def test_ndvi_symmetry_and_bounds() -> None:
    nir = np.linspace(0.01, 1.0, 50)
    red = np.linspace(0.01, 1.0, 50)
    NIR, RED = np.meshgrid(nir, red)
    result = ndvi(NIR, RED)
    assert np.all((result >= -1.0) & (result <= 1.0))


def test_ndwi_flags_water() -> None:
    # Water: high green, very low NIR
    water_val = float(ndwi(np.array([0.20]), np.array([0.03]))[0])
    assert water_val > 0.5

    # Vegetation: low green, high NIR
    veg_val = float(ndwi(np.array([0.10]), np.array([0.60]))[0])
    assert veg_val < 0.0


def test_ndmi_detects_moisture_stress() -> None:
    # Well-hydrated leaves: NIR >> SWIR1
    hydrated = float(ndmi(np.array([0.60]), np.array([0.30]))[0])
    # Water-stressed: NIR closer to SWIR1
    stressed = float(ndmi(np.array([0.55]), np.array([0.50]))[0])
    assert hydrated > stressed


def test_evi_scaling_is_bounded() -> None:
    v = float(evi(np.array([0.55]), np.array([0.10]), np.array([0.06]))[0])
    assert -1.0 <= v <= 1.0


def test_savi_reduces_soil_bias_vs_ndvi() -> None:
    # Sparse cover over bright soil: SAVI should differ from NDVI
    nir = np.array([0.30])
    red = np.array([0.25])
    ndvi_v = float(ndvi(nir, red)[0])
    savi_v = float(savi(nir, red)[0])
    assert ndvi_v != savi_v


def test_compute_all_optical_returns_finite_means() -> None:
    rng = np.random.default_rng(seed=42)
    shape = (32, 32)
    result = compute_all_optical(
        blue=rng.uniform(0.02, 0.10, shape),
        green=rng.uniform(0.04, 0.12, shape),
        red=rng.uniform(0.05, 0.20, shape),
        nir=rng.uniform(0.30, 0.65, shape),
        swir1=rng.uniform(0.15, 0.35, shape),
    )
    assert set(result) == {"ndvi_mean", "ndwi_mean", "ndmi_mean", "evi_mean", "savi_mean"}
    assert all(np.isfinite(v) for v in result.values())


def test_cloud_mask_excludes_masked_pixels() -> None:
    # If we mask everything except one pixel of vegetation, mean = that pixel
    blue = np.array([[0.05, 0.05], [0.05, 0.05]])
    green = np.array([[0.08, 0.08], [0.08, 0.08]])
    red = np.array([[0.10, 0.10], [0.10, 0.10]])
    nir = np.array([[0.60, 0.10], [0.10, 0.10]])
    swir1 = np.array([[0.25, 0.25], [0.25, 0.25]])
    mask = np.array([[False, True], [True, True]])
    r = compute_all_optical(
        blue=blue, green=green, red=red, nir=nir, swir1=swir1, cloud_mask=mask
    )
    # Only the top-left vegetation pixel contributes
    assert r["ndvi_mean"] == pytest.approx((0.60 - 0.10) / (0.60 + 0.10), abs=1e-6)


def test_radar_rvi_is_positive_over_vegetation() -> None:
    vh = np.array([[0.05, 0.06]])
    vv = np.array([[0.15, 0.14]])
    r = compute_radar(vh=vh, vv=vv)
    assert r["rvi_mean"] > 0.0
