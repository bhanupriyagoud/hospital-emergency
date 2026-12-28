"""Persistent Patient and Encounter SQLAlchemy models."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    BedAllocationStatus,
    BedRequirement,
    CaseStatus,
    Gender,
    PriorityLevel,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Patient(Base):
    """Registered patient demographic record persisted in PostgreSQL."""

    __tablename__ = "patients"
    __table_args__ = (
        CheckConstraint("age >= 0 AND age <= 130", name="valid_age_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    patient_code: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    gender: Mapped[Gender] = mapped_column(
        Enum(Gender, name="patient_gender", native_enum=False),
        nullable=False,
    )
    contact_number: Mapped[str] = mapped_column(String(32), nullable=False)
    address: Mapped[str] = mapped_column(String(300), nullable=False)
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    encounters: Mapped[list["Encounter"]] = relationship(
        back_populates="patient",
        cascade="all, delete-orphan",
    )


class Encounter(Base):
    """Emergency department encounter linked to a Patient record.

    `triage_priority` must always be explicitly assigned by authorized staff;
    it is never automatically inferred.
    """

    __tablename__ = "encounters"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    encounter_code: Mapped[str] = mapped_column(
        String(32), unique=True, index=True, nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    department: Mapped[str] = mapped_column(
        String(120), index=True, nullable=False
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    chief_complaint: Mapped[str | None] = mapped_column(
        String(240), nullable=True
    )
    required_bed_category: Mapped[str | None] = mapped_column(
        String(60), nullable=True
    )
    required_equipment: Mapped[str | None] = mapped_column(
        String(240), nullable=True
    )
    arrived_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
    status: Mapped[CaseStatus] = mapped_column(
        Enum(CaseStatus, name="encounter_status", native_enum=False),
        index=True,
        nullable=False,
        default=CaseStatus.TRIAGED,
    )
    triage_priority: Mapped[PriorityLevel] = mapped_column(
        Enum(PriorityLevel, name="encounter_priority", native_enum=False),
        index=True,
        nullable=False,
    )
    bed_requirement: Mapped[BedRequirement] = mapped_column(
        Enum(BedRequirement, name="bed_requirement", native_enum=False),
        index=True,
        nullable=False,
        default=BedRequirement.UNDECIDED,
    )
    bed_allocation_status: Mapped[BedAllocationStatus] = mapped_column(
        Enum(BedAllocationStatus, name="bed_allocation_status", native_enum=False),
        index=True,
        nullable=False,
        default=BedAllocationStatus.NONE,
    )
    assigned_bed_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("beds.id", ondelete="SET NULL", use_alter=True, name="fk_encounters_assigned_bed_id_beds"),
        nullable=True,
    )
    registered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    patient: Mapped[Patient] = relationship(back_populates="encounters")
