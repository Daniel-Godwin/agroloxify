from datetime import datetime
from enum import StrEnum
from uuid import UUID

from geoalchemy2 import Geometry
from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import TenantScopedMixin, TimestampMixin, UUIDPkMixin


class MediaKind(StrEnum):
    PHOTO = "photo"
    VIDEO = "video"
    VOICE_NOTE = "voice_note"
    RECEIPT = "receipt"


class MediaAsset(UUIDPkMixin, TenantScopedMixin, TimestampMixin, Base):
    """Any file uploaded by anyone. Preserves EXIF, hash, and phash."""

    __tablename__ = "media_assets"

    activity_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("activity_logs.id", ondelete="SET NULL"), index=True
    )
    uploaded_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[MediaKind] = mapped_column(String(20), nullable=False)

    r2_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    # Chain of custody
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    phash: Mapped[str | None] = mapped_column(String(32), index=True)

    # EXIF-derived
    exif_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gps_point: Mapped[str | None] = mapped_column(Geometry(geometry_type="POINT", srid=4326))
