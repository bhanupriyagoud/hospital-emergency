"""Pydantic schemas for Patient and Encounter registration and retrieval."""

from datetime import datetime
import re
import uuid

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    BedAllocationStatus,
    BedRequirement,
    CaseStatus,
    Gender,
    PriorityLevel,
)

MOBILE_PATTERN = re.compile(r"^[0-9]{10}$")


class PatientEncounterCreateRequest(BaseModel):
    """Atomic intake registration payload creating a Patient and Encounter.

    `triage_priority` is strictly required with no default value so staff must
    explicitly assign priority.
    """

    full_name: str = Field(min_length=2, max_length=160)
    age: int = Field(ge=0, le=130)
    gender: Gender
    contact_number: str = Field(min_length=10, max_length=10)
    address: str = Field(min_length=4, max_length=300)
    department: str = Field(min_length=2, max_length=120)
    triage_priority: PriorityLevel
    status: CaseStatus = CaseStatus.TRIAGED
    chief_complaint: str | None = Field(default=None, max_length=240)
    required_bed_category: str | None = Field(default=None, max_length=60)
    required_equipment: str | None = Field(default=None, max_length=240)

    @field_validator("full_name", "address", "department")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Field must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("contact_number")
    @classmethod
    def validate_contact_number(cls, value: str) -> str:
        cleaned = value.strip()
        if not MOBILE_PATTERN.match(cleaned):
            raise ValueError("Mobile number must contain exactly 10 digits.")
        return cleaned

    @field_validator("chief_complaint")
    @classmethod
    def strip_complaint(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("status")
    @classmethod
    def validate_intake_status(cls, value: CaseStatus) -> CaseStatus:
        allowed = {
            CaseStatus.INCOMING_EMS,
            CaseStatus.TRIAGED,
            CaseStatus.AWAITING_BED,
            CaseStatus.IN_TREATMENT,
        }
        if value not in allowed:
            raise ValueError("Initial encounter status must be an active intake state.")
        return value


class PatientResponse(BaseModel):
    """Patient record returned to authorized hospital staff."""

    id: uuid.UUID
    patient_code: str
    full_name: str
    age: int
    gender: Gender
    contact_number: str
    address: str
    registered_at: datetime
    is_synthetic: bool


class EncounterResponse(BaseModel):
    """Encounter record joined with key patient metadata."""

    id: uuid.UUID
    encounter_code: str
    patient_id: uuid.UUID
    patient_code: str
    patient_name: str
    age: int
    gender: Gender
    contact_number: str
    address: str
    department: str
    chief_complaint: str | None
    required_bed_category: str | None = None
    required_equipment: str | None = None
    registered_at: datetime
    arrived_at: datetime
    wait_minutes: int
    status: CaseStatus
    status_label: str
    triage_priority: PriorityLevel
    bed_requirement: BedRequirement
    bed_requirement_label: str
    bed_allocation_status: BedAllocationStatus
    bed_allocation_status_label: str
    assigned_bed_id: uuid.UUID | None = None
    assigned_bed_code: str | None = None
    active_hold_id: uuid.UUID | None = None
    hold_expires_at: datetime | None = None
    version: int = 1
    is_synthetic: bool


class EncounterUpdateRequest(BaseModel):
    """Version-aware partial update payload enforcing optimistic concurrency (MED-08)."""

    version: int = Field(ge=1)
    triage_priority: PriorityLevel | None = None
    priority_reason: str | None = Field(default=None, max_length=300)
    status: CaseStatus | None = None
    department: str | None = Field(default=None, min_length=2, max_length=120)
    chief_complaint: str | None = Field(default=None, max_length=240)


class RecentEncountersPageResponse(BaseModel):
    """Paginated response of recently registered patients and encounters."""

    items: list[EncounterResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class PatientEncounterCreateResponse(BaseModel):
    """Confirmation payload after registering a patient and encounter."""

    patient: PatientResponse
    encounter: EncounterResponse
