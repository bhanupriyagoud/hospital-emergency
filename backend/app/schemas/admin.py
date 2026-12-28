"""Pydantic schemas for Admin overview, Role/Permission matrix, Reports, and Transfers."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, Field

from app.models.enums import (
    HospitalRole,
    PriorityLevel,
    TransferDirection,
    TransferStatus,
)
from app.schemas.dashboard import (
    ActivityEventResponse,
    EquipmentItemResponse,
    PriorityBreakdownItem,
)


class AdminOverviewResponse(BaseModel):
    """Real-time hospital-wide administrative metrics aggregated from PostgreSQL."""

    total_patients: int
    active_emergency_cases: int = 0
    total_staff: int
    pending_staff_approvals: int
    approved_staff: int
    active_staff: int
    inactive_staff: int
    on_duty_staff: int
    off_duty_staff: int
    on_leave_staff: int
    total_beds: int
    available_beds: int
    occupied_beds: int
    held_beds: int
    maintenance_beds: int
    patients_awaiting_beds: int
    total_equipment: int = 0
    available_equipment: int = 0
    in_use_equipment: int = 0
    maintenance_equipment: int = 0
    pending_transfers: int
    priority_distribution: list[PriorityBreakdownItem]
    equipment_summary: list[EquipmentItemResponse]
    recent_audit_logs: list[ActivityEventResponse]
    generated_at: datetime


class PermissionCatalogItem(BaseModel):
    key: str
    label: str
    description: str


class RolePermissionEntry(BaseModel):
    role: HospitalRole
    role_label: str
    permissions: dict[str, bool]


class RolePermissionsMatrixResponse(BaseModel):
    catalog: list[PermissionCatalogItem]
    roles: list[RolePermissionEntry]


class UpdateRolePermissionsRequest(BaseModel):
    permissions: dict[str, bool]


class AdminReportResponse(BaseModel):
    report_type: str
    title: str
    columns: list[str]
    rows: list[dict[str, Any]]
    summary: dict[str, Any] = Field(default_factory=dict)
    generated_at: datetime


class TransferCreateRequest(BaseModel):
    direction: TransferDirection
    from_unit: str = Field(min_length=2, max_length=120)
    to_unit: str = Field(min_length=2, max_length=120)
    priority: PriorityLevel
    notes: str | None = Field(default=None, max_length=240)


class TransferUpdateRequest(BaseModel):
    status: TransferStatus | None = None
    assigned_dispatcher_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=240)
