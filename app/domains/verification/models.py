from enum import StrEnum
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import TenantScopedMixin, TimestampMixin, UUIDPkMixin


class VerificationStatus(StrEnum):
    GREEN = "green"
    AMBER = "amber"
    RED = "red"


class VerificationSubjectType(StrEnum):
    ACTIVITY = "activity"
    EXPENSE = "expense"
    HARVEST = "harvest"


class VerificationEvent(UUIDPkMixin, TenantScopedMixin, TimestampMixin, Base):
    """A confidence-scored assessment of a claim.

    Written by the verification service after cross-checking a subject against
    the evidence pillars. Never edited in place — new events supersede old ones,
    the newest event per subject is the current status.
    """

    __tablename__ = "verification_events"

    subject_type: Mapped[VerificationSubjectType] = mapped_column(String(20), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False, index=True)

    status: Mapped[VerificationStatus] = mapped_column(String(10), nullable=False)
    # Rule results, e.g. [{"rule": "geofence_ok", "pass": true}, ...]
    reasons: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    summary: Mapped[str | None] = mapped_column(Text)

    # Optional link to the specific pieces of evidence used
    evidence_refs: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    # Present if a Claude Vision cross-check contributed (v1.1)
    ai_verified_media_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL")
    )
