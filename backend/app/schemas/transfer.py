"""Pydantic schemas for atomic resource-bundle patient transfers (MED-06, MED-07)."""

from datetime import datetime
import uuid

from pydantic import BaseModel, Field

from app.models.enums import HospitalRole, PriorityLevel, TransferDirection, TransferStatus


class AtomicTransferRequest(BaseModel):
    """Request to atomically transfer an encounter's bed and resource bundle."""

    encounter_id: uuid.UUID
    destination_department: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=5, max_length=300)
    require_bed: bool = True
    destination_bed_category: str | None = Field(default=None, max_length=60)
    # When None, inherits categories/role from active source bundle (if any).
    destination_equipment_categories: list[str] | None = None
    destination_staff_role: HospitalRole | None = None
    notes: str | None = Field(default=None, max_length=240)


class TransferRecordResponse(BaseModel):
    """Full audit and assignment record for an atomic patient transfer."""

    id: uuid.UUID
    transfer_code: str
    encounter_id: uuid.UUID | None = None
    encounter_code: str | None = None
    patient_id: uuid.UUID | None = None
    patient_code: str | None = None
    direction: TransferDirection
    from_unit: str
    to_unit: str
    source_bed_id: uuid.UUID | None = None
    source_bed_code: str | None = None
    destination_bed_id: uuid.UUID | None = None
    destination_bed_code: str | None = None
    source_bundle_id: uuid.UUID | None = None
    destination_bundle_id: uuid.UUID | None = None
    priority: PriorityLevel
    status: TransferStatus
    requested_by_user_id: uuid.UUID | None = None
    requested_by_name: str | None = None
    reason: str | None = None
    failure_reason: str | None = None
    notes: str | None = None
    requested_at: datetime
    completed_at: datetime | None = None
    failed_at: datetime | None = None
    assigned_resources: list[str] = Field(default_factory=list)
    released_resources: list[str] = Field(default_factory=list)
    message: str | None = None
