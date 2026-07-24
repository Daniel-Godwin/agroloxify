"""Media assets and their chain of custody.

Two-phase upload lifecycle:
    1. `pending`   — MediaAsset row inserted at upload-intent time. r2_key
                     reserved, presigned URL issued, but sha256/size unknown.
    2. `finalized` — After client confirms upload, server downloads the object
                     from R2, computes sha256/phash, extracts EXIF, and marks
                     it finalized. Only finalized assets count as evidence.
    3. `rejected`  — Upload completed but failed validation (missing EXIF,
                     gallery-uploaded photo, duplicate phash, size mismatch,
                     etc). Row is retained for audit; the R2 object is deleted
                     asynchronously by a cleanup job.

sha256 and size_bytes are nullable during the pending phase. They become
non-null after finalization. Client code MUST check status before treating
an asset as evidence.
"""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from geoalchemy2 import Geometry
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import TenantScopedMixin, TimestampMixin, UUIDPkMixin


class MediaKind(StrEnum):
    PHOTO = "photo"
    VIDEO = "video"
    VOICE_NOTE = "voice_note"
    RECEIPT = "receipt"


class MediaStatus(StrEnum):
    PENDING = "pending"
    FINALIZED = "finalized"
    REJECTED = "rejected"


class MediaAsset(UUIDPkMixin, TenantScopedMixin, TimestampMixin, Base):
    """Any file uploaded by anyone. Preserves EXIF, hash, and phash."""

    __tablename__ = "media_assets"

    activity_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("activity_logs.id", ondelete="SET NULL"),
        index=True,
    )
    uploaded_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[MediaKind] = mapped_column(String(20), nullable=False)
    status: Mapped[MediaStatus] = mapped_column(
        String(16), nullable=False, default=MediaStatus.PENDING, index=True
    )

    r2_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(Integer)  # set on finalize

    # Chain of custody — set on finalize
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    phash: Mapped[str | None] = mapped_column(String(32), index=True)

    # EXIF-derived — set on finalize when available
    exif_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gps_point: Mapped[str | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326)
    )

    # If status = rejected, why
    rejection_reason: Mapped[str | None] = mapped_column(Text)
