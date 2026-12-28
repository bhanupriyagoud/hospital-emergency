"""SQLAlchemy models for medical equipment, assignments, maintenance, consumables, and audit history."""

from datetime import date, datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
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
    EquipmentAssignmentStatus,
    EquipmentAssignmentTarget,
    EquipmentRequestStatus,
    EquipmentStatus,
    MaintenanceStatus,
    MaintenanceType,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EquipmentCategory(Base):
    """Configurable hospital medical equipment category."""

    __tablename__ = "equipment_categories"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(
        String(80), unique=True, index=True, nullable=False
    )
    description: Mapped[str | None] = mapped_column(String(240), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    usage_description: Mapped[str | None] = mapped_column(String(400), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class EquipmentDevice(Base):
    """Individually tracked reusable medical device."""

    __tablename__ = "equipment_devices"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    equipment_code: Mapped[str] = mapped_column(
        String(40), unique=True, index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("equipment_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    category: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    equipment_type: Mapped[str] = mapped_column(String(80), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(
        String(120), unique=True, nullable=True
    )
    department: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    warranty_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_maintenance_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    maintenance_due_date: Mapped[date | None] = mapped_column(
        Date, index=True, nullable=True
    )
    image_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    usage_description: Mapped[str | None] = mapped_column(String(400), nullable=True)
    status: Mapped[EquipmentStatus] = mapped_column(
        Enum(EquipmentStatus, name="equipment_status", native_enum=False),
        index=True,
        nullable=False,
        default=EquipmentStatus.AVAILABLE,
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


class EquipmentAssignment(Base):
    """Assignment record linking a device to a patient, department, or location."""

    __tablename__ = "equipment_assignments"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("equipment_devices.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    target_type: Mapped[EquipmentAssignmentTarget] = mapped_column(
        Enum(
            EquipmentAssignmentTarget,
            name="equipment_assignment_target",
            native_enum=False,
        ),
        nullable=False,
    )
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("patients.id", ondelete="SET NULL"), nullable=True
    )
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True
    )
    patient_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    patient_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    target_department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    target_location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_by_name: Mapped[str] = mapped_column(String(160), nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
    expected_return_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    status: Mapped[EquipmentAssignmentStatus] = mapped_column(
        Enum(
            EquipmentAssignmentStatus,
            name="equipment_assignment_status",
            native_enum=False,
        ),
        index=True,
        nullable=False,
        default=EquipmentAssignmentStatus.ACTIVE,
    )
    returned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    returned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    returned_by_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    return_notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    inspected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    inspected_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    inspected_by_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    cleaning_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    safety_check_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )


class EquipmentMaintenanceRecord(Base):
    """Scheduled preventive maintenance, fault reports, and repair logs."""

    __tablename__ = "equipment_maintenance_records"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("equipment_devices.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    maintenance_type: Mapped[MaintenanceType] = mapped_column(
        Enum(MaintenanceType, name="maintenance_type", native_enum=False),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    technician_name: Mapped[str] = mapped_column(String(120), nullable=False)
    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[MaintenanceStatus] = mapped_column(
        Enum(MaintenanceStatus, name="maintenance_status", native_enum=False),
        index=True,
        nullable=False,
        default=MaintenanceStatus.SCHEDULED,
    )
    resolution_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reported_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reported_by_name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class ConsumableStockItem(Base):
    """Consumable supply inventory kept separate from reusable medical devices."""

    __tablename__ = "consumable_stock_items"
    __table_args__ = (
        CheckConstraint("available_quantity >= 0", name="non_negative_available_qty"),
        CheckConstraint("minimum_stock_level >= 0", name="non_negative_min_stock"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    item_code: Mapped[str] = mapped_column(
        String(40), unique=True, index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    unit: Mapped[str] = mapped_column(String(40), nullable=False, default="units")
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    minimum_stock_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    department: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    supplier_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    supplier_contact: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_synthetic_seed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class EquipmentAuditHistory(Base):
    """Immutable audit log of equipment lifecycle events."""

    __tablename__ = "equipment_audit_history"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("equipment_devices.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    equipment_code: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    equipment_name: Mapped[str] = mapped_column(String(160), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    details: Mapped[str] = mapped_column(String(500), nullable=False)
    staff_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    staff_name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )


class EquipmentRequest(Base):
    """Staff request for reusable hospital equipment with admin approval workflow."""

    __tablename__ = "equipment_requests"
    __table_args__ = (
        CheckConstraint("requested_quantity >= 1", name="positive_requested_qty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    request_code: Mapped[str] = mapped_column(
        String(40), unique=True, index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    department: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    patient_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    encounter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True
    )
    purpose: Mapped[str] = mapped_column(String(400), nullable=False)
    status: Mapped[EquipmentRequestStatus] = mapped_column(
        Enum(
            EquipmentRequestStatus,
            name="equipment_request_status",
            native_enum=False,
        ),
        index=True,
        nullable=False,
        default=EquipmentRequestStatus.PENDING,
    )
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    requested_by_name: Mapped[str] = mapped_column(String(160), nullable=False)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    review_notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    assigned_device_codes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    assigned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    returned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
