"""Physical Bed, BedHold, Waiting List, and Allocation History models."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import (
    BedHoldStatus,
    BedStatus,
    PriorityLevel,
    WaitingListStatus,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Bed(Base):
    """Physical hospital bed tracked individually for safe concurrent allocation."""

    __tablename__ = "beds"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    bed_code: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, nullable=False
    )
    department: Mapped[str] = mapped_column(
        String(120), index=True, nullable=False
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    bed_category: Mapped[str] = mapped_column(
        String(60), nullable=False, default="Standard"
    )
    bed_type: Mapped[str] = mapped_column(
        String(60), nullable=False, default="Standard"
    )
    floor_or_ward: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Ground Floor"
    )
    status: Mapped[BedStatus] = mapped_column(
        Enum(BedStatus, name="bed_status", native_enum=False),
        index=True,
        nullable=False,
        default=BedStatus.AVAILABLE,
    )
    current_encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("encounters.id", ondelete="SET NULL"),
        unique=True,
        nullable=True,
    )
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class BedHold(Base):
    """Temporary reservation hold preventing overlapping bed assignments."""

    __tablename__ = "bed_holds"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    bed_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("beds.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("encounters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    held_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[BedHoldStatus] = mapped_column(
        Enum(BedHoldStatus, name="bed_hold_status", native_enum=False),
        index=True,
        nullable=False,
        default=BedHoldStatus.ACTIVE,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class BedWaitingListEntry(Base):
    """Priority-ordered queue of patients awaiting a compatible physical bed."""

    __tablename__ = "bed_waiting_list"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("encounters.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    required_department: Mapped[str] = mapped_column(
        String(120), index=True, nullable=False
    )
    required_bed_type: Mapped[str] = mapped_column(
        String(60), nullable=False, default="Standard"
    )
    clinical_priority: Mapped[PriorityLevel] = mapped_column(
        Enum(PriorityLevel, name="waiting_priority", native_enum=False),
        index=True,
        nullable=False,
    )
    status: Mapped[WaitingListStatus] = mapped_column(
        Enum(WaitingListStatus, name="waiting_list_status", native_enum=False),
        index=True,
        nullable=False,
        default=WaitingListStatus.WAITING,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class BedAllocationHistory(Base):
    """Audit trail of bed allocations, reservations, transfers, and discharges."""

    __tablename__ = "bed_allocation_history"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True
    )
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True
    )
    patient_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    patient_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    action: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    previous_bed_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("beds.id", ondelete="SET NULL"), nullable=True
    )
    previous_bed_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_bed_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("beds.id", ondelete="SET NULL"), nullable=True
    )
    new_bed_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    staff_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    staff_name: Mapped[str] = mapped_column(String(160), nullable=False)
    allocated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
