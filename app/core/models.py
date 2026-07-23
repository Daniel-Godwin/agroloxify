"""Shared model mixins used by every domain.

Keeps timestamp and UUID-PK behaviour consistent across the codebase.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, declared_attr, mapped_column


class UUIDPkMixin:
    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TenantScopedMixin:
    """Every non-root table carries `farm_id` and is queried with it in the WHERE clause.

    Multi-tenancy discipline: repository methods MUST filter by farm_id. See
    `app/core/tenancy.py` for the enforcement helpers.
    """

    @declared_attr
    def farm_id(cls) -> Mapped[UUID]:  # noqa: N805
        from sqlalchemy import ForeignKey

        return mapped_column(
            PG_UUID(as_uuid=True),
            ForeignKey("farms.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
