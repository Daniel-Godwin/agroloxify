"""Chain-of-custody utilities.

All functions here are pure: bytes in, values out. No I/O, no DB, no R2.
This isolation makes the verification pipeline exhaustively testable and
makes it safe to run any of these on untrusted user input.

Three things happen after an upload lands in R2:

    1. Cryptographic hash (SHA-256) — proves the file has not been altered
       since ingest. Recorded on the MediaAsset row. Any later mismatch means
       tampering somewhere in the stack.

    2. Perceptual hash (pHash) — detects visually similar images even after
       resizing, recompression, or minor edits. Used to catch reused receipt
       photos and copy-pasted "planting" photos.

    3. EXIF extraction — reads the camera-embedded metadata:
       - `DateTimeOriginal`: when the shutter fired
       - GPS coordinates: where the shot was taken
       - Camera make/model: presence of these fields is a strong signal the
         photo came from a camera app rather than a gallery-picker or a
         screenshot.

Anything missing from #3 is treated as suspicious. We don't outright reject
missing EXIF (some legitimate scenarios lose it), but we downgrade the
verification confidence and surface the gap to the owner.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import imagehash
from PIL import ExifTags, Image

# Reverse lookup: tag name -> EXIF tag id
_EXIF_TAG_ID: Final[dict[str, int]] = {v: k for k, v in ExifTags.TAGS.items()}
_GPS_TAG_ID: Final[dict[str, int]] = {v: k for k, v in ExifTags.GPSTAGS.items()}


@dataclass(frozen=True)
class ExifSummary:
    """The subset of EXIF fields the trust layer actually cares about."""

    captured_at: datetime | None
    gps_lat: float | None
    gps_lon: float | None
    camera_make: str | None
    camera_model: str | None
    orientation: int | None
    software: str | None

    @property
    def has_camera_signature(self) -> bool:
        """True if the metadata looks like it came from a camera, not a picker.

        Rationale: gallery-picker uploads and screenshots almost always strip
        camera make/model. Camera apps (system camera, WhatsApp camera capture,
        our own PWA's getUserMedia flow) preserve them. Not perfect — a
        determined adversary can synthesize EXIF — but raises the cost of the
        attack from "download and re-upload" to "install exiftool and learn it."
        """
        return bool(self.camera_make and self.camera_model)


# ---------------------------------------------------------------------------
# Hashing
# ---------------------------------------------------------------------------


def sha256_hex(data: bytes) -> str:
    """Cryptographic hash. 64 hex chars."""
    return hashlib.sha256(data).hexdigest()


def perceptual_hash(image_bytes: bytes) -> str | None:
    """Perceptual hash of an image, as a 16-char hex string.

    Returns None if the bytes aren't a decodable image (which for our purposes
    just means "we can't phash it" — the caller decides whether that's a
    rejection or an amber flag).

    Uses pHash (DCT-based). Robust to JPEG re-encoding, resizing, small crops,
    and colour shifts — exactly the transformations someone would apply if
    reusing a photo.
    """
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            return str(imagehash.phash(img))
    except Exception:
        return None


def phash_distance(a: str, b: str) -> int:
    """Hamming distance between two hex-encoded pHashes.

    Interpretation for 64-bit pHashes:
        0-5    almost certainly the same image
        6-10   likely the same image with modifications
        11-15  possibly related, needs review
        16+    unrelated
    """
    return imagehash.hex_to_hash(a) - imagehash.hex_to_hash(b)


# ---------------------------------------------------------------------------
# EXIF extraction
# ---------------------------------------------------------------------------


def extract_exif(image_bytes: bytes) -> ExifSummary:
    """Extract the trust-relevant subset of EXIF.

    Never raises on missing or malformed EXIF — returns an ExifSummary with
    every field set to None. This is deliberate: EXIF parsing is a common
    corruption vector, and we don't want a bad photo to crash the ingest
    pipeline.
    """
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            exif = img.getexif()
            if not exif:
                return _empty()

            captured_at = _read_captured_at(exif)
            gps_lat, gps_lon = _read_gps(exif)

            return ExifSummary(
                captured_at=captured_at,
                gps_lat=gps_lat,
                gps_lon=gps_lon,
                camera_make=_read_str(exif, "Make"),
                camera_model=_read_str(exif, "Model"),
                orientation=_read_int(exif, "Orientation"),
                software=_read_str(exif, "Software"),
            )
    except Exception:
        return _empty()


def _empty() -> ExifSummary:
    return ExifSummary(
        captured_at=None,
        gps_lat=None,
        gps_lon=None,
        camera_make=None,
        camera_model=None,
        orientation=None,
        software=None,
    )


def _read_str(exif, tag_name: str) -> str | None:
    tag_id = _EXIF_TAG_ID.get(tag_name)
    if tag_id is None:
        return None
    v = exif.get(tag_id)
    if not v:
        return None
    if isinstance(v, bytes):
        v = v.decode("utf-8", errors="ignore")
    return str(v).strip() or None


def _read_int(exif, tag_name: str) -> int | None:
    tag_id = _EXIF_TAG_ID.get(tag_name)
    if tag_id is None:
        return None
    v = exif.get(tag_id)
    if v is None:
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _read_captured_at(exif) -> datetime | None:
    """Pillow's EXIF exposes DateTimeOriginal via a nested IFD. Try both the
    top-level DateTime and the nested Exif IFD, in that order.
    """
    # Nested EXIF IFD (where DateTimeOriginal actually lives)
    try:
        exif_ifd = exif.get_ifd(_EXIF_TAG_ID.get("ExifOffset") or 0x8769)
        raw = exif_ifd.get(_EXIF_TAG_ID.get("DateTimeOriginal") or 0x9003)
        if raw:
            return _parse_exif_datetime(raw)
    except Exception:
        pass

    # Top-level DateTime (fallback)
    raw = _read_str(exif, "DateTime")
    if raw:
        return _parse_exif_datetime(raw)
    return None


def _parse_exif_datetime(raw: str | bytes) -> datetime | None:
    """EXIF format: 'YYYY:MM:DD HH:MM:SS' (yes, colons in the date part)."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="ignore")
    raw = raw.strip().rstrip("\x00")
    try:
        return datetime.strptime(raw, "%Y:%m:%d %H:%M:%S").replace(tzinfo=UTC)
    except ValueError:
        return None


def _read_gps(exif) -> tuple[float | None, float | None]:
    """Extract decimal-degree lat/lon from EXIF GPSInfo, if present."""
    try:
        gps_ifd_id = _EXIF_TAG_ID.get("GPSInfo") or 0x8825
        gps_ifd = exif.get_ifd(gps_ifd_id)
        if not gps_ifd:
            return (None, None)

        lat_ref = gps_ifd.get(_GPS_TAG_ID.get("GPSLatitudeRef") or 1)
        lat_raw = gps_ifd.get(_GPS_TAG_ID.get("GPSLatitude") or 2)
        lon_ref = gps_ifd.get(_GPS_TAG_ID.get("GPSLongitudeRef") or 3)
        lon_raw = gps_ifd.get(_GPS_TAG_ID.get("GPSLongitude") or 4)

        if not all([lat_ref, lat_raw, lon_ref, lon_raw]):
            return (None, None)

        lat = _dms_to_decimal(lat_raw, lat_ref)
        lon = _dms_to_decimal(lon_raw, lon_ref)
        return (lat, lon)
    except Exception:
        return (None, None)


def _dms_to_decimal(dms, ref) -> float | None:
    """Convert EXIF DMS ((degrees, minutes, seconds), ref) to decimal degrees."""
    try:
        d, m, s = (float(x) for x in dms)
        decimal = d + m / 60.0 + s / 3600.0
        if isinstance(ref, bytes):
            ref = ref.decode("ascii", errors="ignore")
        if ref in ("S", "W"):
            decimal = -decimal
        return decimal
    except (TypeError, ValueError):
        return None
