from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.email import email_enabled
from app.core.models import TimestampMixin, UUIDPkMixin


class UserRole(StrEnum):
    OWNER = "owner"
    MANAGER = "manager"
    WORKER = "worker"


class User(UUIDPkMixin, TimestampMixin, Base):
    """Any human interacting with a farm.

    Owner accounts are created via signup and may have farm_id NULL until they
    create their first farm. Manager and worker accounts are provisioned by the
    owner and always carry farm_id.
    """

    __tablename__ = "users"

    farm_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    email: Mapped[str | None] = mapped_column(String(320), unique=True, index=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phone: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[UserRole] = mapped_column(String(20), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    whatsapp_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Carried by every token. Raising it ends the user's earlier sign-ins.
    token_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    @property
    def email_check_pending(self) -> bool:
        """Whether to ask the user to confirm their address."""
        return bool(self.email) and self.email_verified_at is None and email_enabled()
