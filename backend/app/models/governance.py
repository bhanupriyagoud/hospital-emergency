"""Audit models for priority changes (MED-01) and supervisor overrides (MED-11)."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import DateTime, Enum, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import PriorityLevel


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PriorityChangeRecord(Base):
    """Immutable audit record of every staff-authorized triage priority change."""

    __tablename__ = "priority_change_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("encounters.id", ondelete="CASCADE"), index=True, nullable=False
    )
    old_priority: Mapped[PriorityLevel] = mapped_column(
        Enum(PriorityLevel, name="priority_change_old", native_enum=False),
        nullable=False,
    )
    new_priority: Mapped[PriorityLevel] = mapped_column(
        Enum(PriorityLevel, name="priority_change_new", native_enum=False),
        nullable=False,
    )
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )


class SupervisorOverrideAudit(Base):
    """Structured audit record for every supervisor override attempt (applied or rejected)."""

    __tablename__ = "supervisor_override_audits"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    supervisor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    target_resource_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_resource_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True, nullable=False)
    target_resource_code: Mapped[str] = mapped_column(String(40), nullable=False)
    requested_action: Mapped[str] = mapped_column(String(60), nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
