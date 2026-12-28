"""Pydantic schemas for real-time category availability, equipment requests & condition return."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, Field

from app.models.enums import EquipmentRequestStatus
from app.schemas.equipment import EquipmentDeviceResponse


class DepartmentAvailabilityRow(BaseModel):
    department: str
    total: int
    available: int
    in_use: int
    reserved: int
    under_maintenance: int
    unavailable: int


class CategoryAvailabilityResponse(BaseModel):
    category: str
    image_url: str | None = None
    usage_description: str | None = None
    total_quantity: int
    available_quantity: int
    in_use_quantity: int
    reserved_quantity: int
    under_maintenance_quantity: int
    pending_inspection_quantity: int
    unavailable_quantity: int
    condition_summary: str
    department_summary: list[DepartmentAvailabilityRow]
    devices: list[EquipmentDeviceResponse]
    last_updated_at: datetime | None = None


class EquipmentRequestCreatePayload(BaseModel):
    category: str = Field(min_length=2, max_length=80)
    requested_quantity: int = Field(ge=1, le=50)
    department: str = Field(min_length=2, max_length=120)
    patient_code: str | None = Field(default=None, max_length=40)
    purpose: str = Field(min_length=3, max_length=400)


class EquipmentRequestReviewPayload(BaseModel):
    notes: str | None = Field(default=None, max_length=300)


class EquipmentRequestAssignPayload(BaseModel):
    device_id: uuid.UUID
    patient_code: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=300)


class EquipmentConditionReturnPayload(BaseModel):
    condition: Literal["good", "needs_inspection", "damaged"]
    mark_unavailable_if_damaged: bool = False
    return_notes: str | None = Field(default=None, max_length=400)


class EquipmentRequestResponse(BaseModel):
    id: uuid.UUID
    request_code: str
    category: str
    requested_quantity: int
    department: str
    patient_code: str | None = None
    encounter_id: uuid.UUID | None = None
    purpose: str
    status: EquipmentRequestStatus
    status_label: str
    requested_by_user_id: uuid.UUID | None = None
    requested_by_name: str
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    assigned_device_codes: str | None = None
    assigned_at: datetime | None = None
    returned_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
