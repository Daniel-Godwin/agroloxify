"""Unit tests for chain-of-custody utilities.

Pure functions — no R2, no DB, no HTTP. Uses PIL to synthesize test images.
"""

from __future__ import annotations

import io
import os
import random
from datetime import UTC, datetime

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

import pytest  # noqa: E402
from PIL import Image  # noqa: E402

from app.domains.media.custody import (  # noqa: E402
    extract_exif,
    perceptual_hash,
    phash_distance,
    sha256_hex,
)


# ---------------- helpers ----------------

def _textured_jpeg(seed: int, size: tuple[int, int] = (128, 128)) -> bytes:
    """Reproducible pseudo-random image bytes with real spectral content
    (so pHash actually discriminates)."""
    r = random.Random(seed)
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(size[1]):
        for x in range(size[0]):
            px[x, y] = (r.randint(0, 255), r.randint(0, 255), r.randint(0, 255))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _solid_jpeg(color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (64, 64), color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


# ---------------- sha256 ----------------

def test_sha256_is_deterministic() -> None:
    data = b"the quick brown fox"
    assert sha256_hex(data) == sha256_hex(data)


def test_sha256_is_64_hex_chars() -> None:
    result = sha256_hex(b"anything")
    assert len(result) == 64
    assert all(c in "0123456789abcdef" for c in result)


def test_sha256_differs_by_one_byte() -> None:
    a = sha256_hex(b"content-A")
    b = sha256_hex(b"content-B")
    assert a != b


# ---------------- perceptual hash ----------------

def test_phash_identical_images_have_distance_zero() -> None:
    photo = _textured_jpeg(seed=42)
    p1 = perceptual_hash(photo)
    p2 = perceptual_hash(photo)
    assert p1 == p2
    assert p1 is not None
    assert phash_distance(p1, p2) == 0


def test_phash_different_images_have_large_distance() -> None:
    p_a = perceptual_hash(_textured_jpeg(seed=1))
    p_b = perceptual_hash(_textured_jpeg(seed=99))
    assert p_a and p_b
    # Random textured images should be far apart in phash space
    assert phash_distance(p_a, p_b) > 15


def test_phash_returns_none_for_non_image_bytes() -> None:
    assert perceptual_hash(b"this is not an image") is None
    assert perceptual_hash(b"") is None


def test_phash_hex_string_is_16_chars() -> None:
    p = perceptual_hash(_textured_jpeg(seed=5))
    assert p is not None
    assert len(p) == 16


# ---------------- EXIF ----------------

def test_exif_missing_returns_empty_summary() -> None:
    """PIL-generated JPEG has no EXIF by default — everything should be None,
    and has_camera_signature must be False."""
    summary = extract_exif(_solid_jpeg((100, 150, 200)))
    assert summary.captured_at is None
    assert summary.gps_lat is None
    assert summary.gps_lon is None
    assert summary.camera_make is None
    assert summary.camera_model is None
    assert summary.has_camera_signature is False


def test_exif_never_raises_on_junk_bytes() -> None:
    summary = extract_exif(b"not an image, not exif, just junk")
    assert summary.has_camera_signature is False


def test_exif_camera_signature_true_when_make_and_model_present() -> None:
    """Directly construct an ExifSummary — we're testing the property logic,
    not the parser (which is tested with real EXIF elsewhere / integration)."""
    from app.domains.media.custody import ExifSummary

    with_camera = ExifSummary(
        captured_at=datetime(2026, 10, 15, 9, 30, tzinfo=UTC),
        gps_lat=9.05,
        gps_lon=7.49,
        camera_make="Samsung",
        camera_model="SM-A505F",
        orientation=1,
        software=None,
    )
    assert with_camera.has_camera_signature is True

    without = ExifSummary(
        captured_at=None,
        gps_lat=None,
        gps_lon=None,
        camera_make=None,
        camera_model=None,
        orientation=None,
        software=None,
    )
    assert without.has_camera_signature is False


def test_exif_camera_signature_false_when_only_make_present() -> None:
    """A partial signature isn't a signature. Both fields required."""
    from app.domains.media.custody import ExifSummary

    partial = ExifSummary(
        captured_at=None,
        gps_lat=None,
        gps_lon=None,
        camera_make="Samsung",
        camera_model=None,
        orientation=None,
        software=None,
    )
    assert partial.has_camera_signature is False


# ---------------- integration-ish ----------------

@pytest.mark.parametrize("seed", [1, 42, 100, 999])
def test_hash_pipeline_end_to_end(seed: int) -> None:
    photo = _textured_jpeg(seed=seed)

    sha = sha256_hex(photo)
    phash = perceptual_hash(photo)
    exif = extract_exif(photo)

    assert len(sha) == 64
    assert phash is not None and len(phash) == 16
    # PIL-generated images have no EXIF — camera signature must be False.
    assert exif.has_camera_signature is False
