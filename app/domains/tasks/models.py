from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import TenantScopedMixin, TimestampMixin, UUIDPkMixin


class TaskKind(StrEnum):
    LAND_PREP = "land_prep"
    PLANTING = "planting"
    WEEDING = "weeding"
    SPRAYING = "spraying"
    FERTILIZING = "fertilizing"
    IRRIGATION = "irrigation"
    HARVEST = "harvest"
    LIVESTOCK_CHECK = "livestock_check"
    INSPECTION = "inspection"
    OTHER = "other"


class TaskStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Task(UUIDPkMixin, TenantScopedMixin, TimestampMixin, Base):
    __tablename__ = "tasks"

    plot_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plots.id", ondelete="CASCADE"), index=True
    )
    assigned_to: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[TaskKind] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[TaskStatus] = mapped_column(
        String(20), nullable=False, default=TaskStatus.PENDING
    )
