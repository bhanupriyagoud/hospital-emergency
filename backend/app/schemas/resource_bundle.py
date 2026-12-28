"""Pydantic schemas for atomic resource-bundle allocation and holds (MED-03, MED-04, MED-05)."""

from datetime import datetime
import uuid

from pydantic import BaseModel, Field

from app.models.enums import HospitalRole, ResourceHoldStatus


class ResourceBundleHoldRequest(BaseModel):
    """Request to atomically match and hold bed + equipment + qualified staff."""

    encounter_id: uuid.UUID
    require_bed: bool = True
    bed_category: str | None = Field(default=None, max_length=60)
    equipment_categories: list[str] = Field(default_factory=list)
    staff_role: HospitalRole | None = None
    hold_minutes: int = Field(default=10, ge=1, le=60)
    notes: str | None = Field(default=None, max_length=300)


class ResourceBundleItemResponse(BaseModel):
    id: uuid.UUID
    resource_type: str
    resource_id: uuid.UUID
    resource_code: str
    resource_label: str
    is_active: bool
    released_at: datetime | None = None


class ResourceBundleResponse(BaseModel):
    id: uuid.UUID
    bundle_code: str
    encounter_id: uuid.UUID
    encounter_code: str
    patient_id: uuid.UUID
    patient_code: str
    department: str
    required_bed_category: str | None = None
    required_equipment_categories: list[str] = Field(default_factory=list)
    required_staff_role: str | None = None
    status: ResourceHoldStatus
    created_at: datetime
    expires_at: datetime
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None
    expired_at: datetime | None = None
    notes: str | None = None
    items: list[ResourceBundleItemResponse] = Field(default_factory=list)


class ExpireOverdueBundlesResponse(BaseModel):
    expired_count: int
    expired_bundle_codes: list[str] = Field(default_factory=list)
