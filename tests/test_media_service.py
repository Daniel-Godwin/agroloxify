"""Media finalize tests, using rows shaped the way the database returns them."""

from __future__ import annotations

import io
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

from PIL import Image

from app.domains.media.models import MediaAsset, MediaStatus
from app.domains.media.service import MediaService


async def test_finalize_accepts_a_valid_photo() -> None:
    buf = io.BytesIO()
    Image.effect_noise((64, 64), 50).convert("RGB").save(buf, "JPEG")
    body = buf.getvalue()

    # `kind` and `status` are String columns, so loaded rows hold plain strings.
    media = MediaAsset(
        id=uuid4(), farm_id=uuid4(), kind="photo", status="pending",
        r2_key="farm/x/media/y.jpg", content_type="image/jpeg",
    )
    service = MediaService.__new__(MediaService)  # skip building a real R2 client
    service.session = AsyncMock()
    service.repo = SimpleNamespace(
        get=AsyncMock(return_value=media),
        find_by_sha256=AsyncMock(return_value=None),
        find_by_phash=AsyncMock(return_value=None),
    )
    service.r2 = SimpleNamespace(
        head=lambda key: {"ContentLength": len(body)}, download=lambda key: body
    )

    result = await service.finalize_upload(
        actor=SimpleNamespace(require_farm=lambda: media.farm_id), media_id=media.id
    )

    assert result.status == MediaStatus.FINALIZED
    assert result.sha256 and result.phash
