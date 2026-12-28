"""Pydantic schemas for departments, physical beds, waiting list, discharge, transfer, and history."""

from datetime import datetime
import uuid

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    BedAllocationStatus,
    BedHoldStatus,
    BedRequirement,
    BedStatus,
    PriorityLevel,
    WaitingListStatus,
)


class DepartmentCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=120)

    @field_validator("code", "name")
    @classmethod
    def strip_dept_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Value must contain at least 2 characters.")
        return cleaned


class DepartmentUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=24)
    name: str | None = Field(default=None, min_length=2, max_length=120)
    is_active: bool | None = None


class DepartmentOccupancyDetailResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    is_active: bool = True
    total_beds: int
    available_beds: int
    occupied_beds: int
    reserved_beds: int
    maintenance_beds: int
    occupancy_percentage: float
    staff_count: int = 0
    on_duty_staff_count: int = 0


class BedCreateRequest(BaseModel):
    """Create a real physical hospital bed record."""

    bed_code: str = Field(min_length=2, max_length=32)
    department: str = Field(min_length=2, max_length=120)
    bed_category: str = Field(default="Standard", min_length=2, max_length=60)
    bed_type: str = Field(default="Standard", min_length=2, max_length=60)
    floor_or_ward: str = Field(default="Ground Floor", min_length=2, max_length=80)

    @field_validator("bed_code", "department", "bed_category", "bed_type", "floor_or_ward")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Value must contain at least 2 characters.")
        return cleaned


class BedStatusUpdateRequest(BaseModel):
    status: BedStatus


class SupervisorBedOverrideRequest(BaseModel):
    """Supervisor-only override request requiring a mandatory audit reason (MED-11)."""

    action: str = Field(pattern="^(set_available|set_maintenance)$")
    reason: str = Field(min_length=5, max_length=300)

    @field_validator("reason")
    @classmethod
    def strip_override_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Override reason must contain at least 5 characters.")
        return cleaned


class SupervisorOverrideResponse(BaseModel):
    override_id: uuid.UUID
    bed_id: uuid.UUID
    bed_code: str
    action: str
    outcome: str
    reason: str
    message: str


class BedUpdateRequest(BaseModel):
    """Administrator edit payload for physical bed metadata."""

    bed_code: str | None = Field(default=None, min_length=2, max_length=32)
    department: str | None = Field(default=None, min_length=2, max_length=120)
    bed_category: str | None = Field(default=None, min_length=2, max_length=60)
    bed_type: str | None = Field(default=None, min_length=2, max_length=60)
    floor_or_ward: str | None = Field(default=None, min_length=2, max_length=80)


class BedHoldCreateRequest(BaseModel):
    """Request a temporary reservation hold on a specific bed."""

    bed_id: uuid.UUID
    hold_minutes: int = Field(default=10, ge=1, le=30)


class DischargeRequest(BaseModel):
    cleaning_confirmed: bool
    notes: str | None = Field(default=None, max_length=240)


class TransferBedRequest(BaseModel):
    destination_bed_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=240)


class BedItemResponse(BaseModel):
    """Physical bed record returned to authorized staff."""

    id: uuid.UUID
    bed_code: str
    department: str
    bed_category: str
    bed_type: str
    floor_or_ward: str
    status: BedStatus
    current_encounter_id: uuid.UUID | None = None
    current_encounter_code: str | None = None
    current_patient_code: str | None = None
    current_patient_name: str | None = None
    active_hold_id: uuid.UUID | None = None
    hold_expires_at: datetime | None = None
    is_synthetic: bool = False


class BedHoldResponse(BaseModel):
    """Temporary reservation hold details."""

    id: uuid.UUID
    bed_id: uuid.UUID
    bed_code: str
    department: str
    encounter_id: uuid.UUID
    status: BedHoldStatus
    expires_at: datetime
    confirmed_at: datetime | None = None
    released_at: datetime | None = None


class WaitingListEntryResponse(BaseModel):
    id: uuid.UUID
    encounter_id: uuid.UUID
    encounter_code: str
    patient_id: uuid.UUID
    patient_code: str
    patient_name: str
    required_department: str
    required_bed_type: str
    clinical_priority: PriorityLevel
    waiting_minutes: int
    queue_position: int | None = None
    status: WaitingListStatus
    status_label: str
    created_at: datetime


class BedAllocationHistoryResponse(BaseModel):
    id: uuid.UUID
    encounter_id: uuid.UUID | None = None
    patient_code: str | None = None
    patient_name: str | None = None
    action: str
    previous_bed_code: str | None = None
    new_bed_code: str | None = None
    staff_name: str
    allocated_at: datetime | None = None
    ended_at: datetime | None = None
    notes: str | None = None
    created_at: datetime


class BedSummaryResponse(BaseModel):
    total_beds: int
    available_beds: int
    occupied_beds: int
    reserved_beds: int
    maintenance_beds: int
    waiting_count: int
    bed_available_alerts: int


class BedDecisionResponse(BaseModel):
    """Response after selecting No or checking available beds."""

    encounter_id: uuid.UUID
    encounter_code: str
    department: str
    bed_requirement: BedRequirement
    bed_allocation_status: BedAllocationStatus
    encounter_status: str
    available_beds: list[BedItemResponse] = Field(default_factory=list)
    active_hold: BedHoldResponse | None = None
    assigned_bed: BedItemResponse | None = None
    waiting_list_entry: WaitingListEntryResponse | None = None
    message: str


class DischargeResponse(BaseModel):
    encounter_id: uuid.UUID
    encounter_code: str
    released_bed_code: str | None = None
    message: str
    eligible_waiting_patients: list[WaitingListEntryResponse] = Field(default_factory=list)


class TransferBedResponse(BaseModel):
    encounter_id: uuid.UUID
    encounter_code: str
    previous_bed_code: str | None = None
    new_bed_code: str
    destination_department: str
    transfer_code: str
    message: str
    eligible_waiting_patients: list[WaitingListEntryResponse] = Field(default_factory=list)
