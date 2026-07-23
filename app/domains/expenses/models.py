from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import TenantScopedMixin, TimestampMixin, UUIDPkMixin


class ExpenseCategory(StrEnum):
    SEED = "seed"
    FERTILIZER = "fertilizer"
    HERBICIDE = "herbicide"
    PESTICIDE = "pesticide"
    LABOUR = "labour"
    FUEL = "fuel"
    EQUIPMENT = "equipment"
    TRANSPORT = "transport"
    LIVESTOCK = "livestock"
    OTHER = "other"


class ExpenseStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Expense(UUIDPkMixin, TenantScopedMixin, TimestampMixin, Base):
    __tablename__ = "expenses"

    plot_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plots.id", ondelete="SET NULL"), index=True
    )
    activity_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("activity_logs.id", ondelete="SET NULL"), index=True
    )
    submitted_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    receipt_media_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL")
    )

    category: Mapped[ExpenseCategory] = mapped_column(String(24), nullable=False)
    amount_naira: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    supplier: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ExpenseStatus] = mapped_column(
        String(20), nullable=False, default=ExpenseStatus.PENDING
    )
