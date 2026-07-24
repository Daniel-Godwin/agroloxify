"""Unit tests for media Pydantic schemas."""

from __future__ import annotations

import os

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

import pytest  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.domains.media.schemas import UploadIntent  # noqa: E402


def test_upload_intent_accepts_photo() -> None:
    i = UploadIntent(
        kind="photo",  # type: ignore[arg-type]
        content_type="image/jpeg",
        expected_size_bytes=2_500_000,
    )
    assert i.kind.value == "photo"


def test_upload_intent_rejects_zero_size() -> None:
    with pytest.raises(ValidationError):
        UploadIntent(
            kind="photo",  # type: ignore[arg-type]
            content_type="image/jpeg",
            expected_size_bytes=0,
        )


def test_upload_intent_rejects_oversized() -> None:
    with pytest.raises(ValidationError):
        UploadIntent(
            kind="photo",  # type: ignore[arg-type]
            content_type="image/jpeg",
            expected_size_bytes=26 * 1024 * 1024,  # 26 MB, cap is 25
        )


def test_upload_intent_rejects_bad_kind() -> None:
    with pytest.raises(ValidationError):
        UploadIntent(
            kind="pdf",  # type: ignore[arg-type]
            content_type="application/pdf",
            expected_size_bytes=1000,
        )
