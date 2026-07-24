"""Media Pydantic schemas for the two-phase upload flow."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.media.models import MediaKind, MediaStatus


class UploadIntent(BaseModel):
    """Client says 'I want to upload a file with these properties'."""

    kind: MediaKind
    content_type: str = Field(min_length=1, max_length=120)
    expected_size_bytes: int = Field(gt=0, le=25 * 1024 * 1024)
    activity_id: UUID | None = None


class UploadIntentResponse(BaseModel):
    """Server: 'here's where to upload, and how long you have.'"""

    media_id: UUID
    upload_url: str
    r2_key: str
    expires_in_seconds: int


class UploadCompleteResponse(BaseModel):
    media_id: UUID
    status: MediaStatus
    rejection_reason: str | None = None
    sha256: str | None = None
    phash: str | None = None
    exif_captured_at: datetime | None = None


class MediaOut(BaseModel):
    id: UUID
    kind: MediaKind
    status: MediaStatus
    content_type: str
    size_bytes: int | None
    sha256: str | None
    phash: str | None
    exif_captured_at: datetime | None
    rejection_reason: str | None
    created_at: datetime

    # Presigned download URL, generated on demand
    download_url: str | None = None

    model_config = {"from_attributes": True}
