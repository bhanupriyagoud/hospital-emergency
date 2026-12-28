"""Hospital emergency resource coordination operational models."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import (
    ActivityTone,
    CaseStatus,
    PriorityLevel,
    TransferDirection,
    TransferStatus,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Department(Base):
    """Hospital department bed capacity summary."""

    __tablename__ = "departments"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    total_beds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    occupied_beds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class EmergencyCase(Base):
    """Anonymized emergency case entry for triage queue tracking."""

    __tablename__ = "emergency_cases"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    case_code: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, nullable=False
    )
    priority: Mapped[PriorityLevel] = mapped_column(
        Enum(PriorityLevel, name="priority_level", native_enum=False),
        index=True,
        nullable=False,
    )
    complaint: Mapped[str] = mapped_column(String(240), nullable=False)
    zone: Mapped[str] = mapped_column(String(80), nullable=False)
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[CaseStatus] = mapped_column(
        Enum(CaseStatus, name="case_status", native_enum=False),
        index=True,
        nullable=False,
        default=CaseStatus.TRIAGED,
    )
    assigned_role: Mapped[str] = mapped_column(String(120), nullable=False)
    arrived_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class EquipmentItem(Base):
    """Aggregated availability counts per critical equipment type."""

    __tablename__ = "equipment_items"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="Critical Care")
    available_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    in_use_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    maintenance_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class StaffGroup(Base):
    """Active shift coverage counts per clinical role group."""

    __tablename__ = "staff_groups"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    role_name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    unit: Mapped[str] = mapped_column(String(100), nullable=False)
    on_duty_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    on_break_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class PatientTransfer(Base):
    """Inter-department or inter-facility transfer request."""

    __tablename__ = "patient_transfers"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    transfer_code: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, nullable=False
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("emergency_cases.id", ondelete="SET NULL"), nullable=True
    )
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("encounters.id", ondelete="SET NULL"), index=True, nullable=True
    )
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("patients.id", ondelete="SET NULL"), index=True, nullable=True
    )
    direction: Mapped[TransferDirection] = mapped_column(
        Enum(TransferDirection, name="transfer_direction", native_enum=False),
        nullable=False,
    )
    from_unit: Mapped[str] = mapped_column(String(120), nullable=False)
    to_unit: Mapped[str] = mapped_column(String(120), nullable=False)
    source_bed_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("beds.id", ondelete="SET NULL"), nullable=True
    )
    source_bed_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    destination_bed_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("beds.id", ondelete="SET NULL"), nullable=True
    )
    destination_bed_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_bundle_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("resource_bundles.id", ondelete="SET NULL"), nullable=True
    )
    destination_bundle_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("resource_bundles.id", ondelete="SET NULL"), nullable=True
    )
    priority: Mapped[PriorityLevel] = mapped_column(
        Enum(PriorityLevel, name="transfer_priority", native_enum=False),
        nullable=False,
    )
    status: Mapped[TransferStatus] = mapped_column(
        Enum(TransferStatus, name="transfer_status", native_enum=False),
        index=True,
        nullable=False,
        default=TransferStatus.PENDING,
    )
    assigned_dispatcher_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(400), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(240), nullable=True)
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class OperationalActivity(Base):
    """Chronological operational event log (non-PII summaries only)."""

    __tablename__ = "operational_activity"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    summary: Mapped[str] = mapped_column(String(300), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(120), nullable=False)
    tone: Mapped[ActivityTone] = mapped_column(
        Enum(ActivityTone, name="activity_tone", native_enum=False),
        nullable=False,
        default=ActivityTone.INFO,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
