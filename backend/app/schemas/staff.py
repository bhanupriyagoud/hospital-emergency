"""Pydantic schemas for Staff Management and live Staff Availability."""

from datetime import datetime
import uuid

from pydantic import BaseModel, Field

from app.models.enums import (
    HospitalRole,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)


class StaffMemberResponse(BaseModel):
    """Single registered hospital staff member sourced directly from `users`."""

    id: uuid.UUID
    staff_code: str
    username: str
    full_name: str
    email: str
    role: HospitalRole
    role_label: str
    department: str | None = None
    availability_status: StaffAvailabilityStatus
    availability_label: str
    shift_details: str | None = None
    approval_status: StaffApprovalStatus
    approval_label: str
    is_active: bool
    eligible_for_duty: bool
    approved_at: datetime | None = None
    created_at: datetime


class StaffSummaryResponse(BaseModel):
    """Dynamic staff roster totals computed from PostgreSQL `users`."""

    total_registered: int
    approved_count: int
    pending_count: int
    rejected_count: int
    active_count: int
    inactive_count: int
    on_duty_count: int
    available_count: int
    off_duty_count: int = 0
    on_leave_count: int = 0
    eligible_for_duty_count: int


class StaffUpdateRequest(BaseModel):
    """Administrator update payload for a staff member's duty & roster details."""

    role: HospitalRole | None = None
    department: str | None = Field(default=None, max_length=120)
    availability_status: StaffAvailabilityStatus | None = None
    shift_details: str | None = Field(default=None, max_length=120)


class CreateAdminAccountRequest(BaseModel):
    """Admin-only payload to provision an additional Hospital Administrator account."""

    full_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=255)
    username: str | None = Field(default=None, min_length=3, max_length=80)
    temporary_password: str = Field(min_length=12, max_length=128)


class StaffRosterPageResponse(BaseModel):
    """Combined staff summary and filtered staff roster."""

    summary: StaffSummaryResponse
    items: list[StaffMemberResponse]
    is_admin_view: bool
