"""Pydantic response schemas for live dashboard and resource endpoints."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel

from app.models.enums import (
    ActivityTone,
    PriorityLevel,
    TransferDirection,
    TransferStatus,
)
from app.schemas.patient import EncounterResponse


class KpiSummary(BaseModel):
    """Aggregated top-level KPI metrics computed from PostgreSQL."""

    active_cases: int
    critical_cases: int
    emergent_cases: int
    waiting_cases: int
    avg_wait_minutes: int | None
    available_beds: int
    held_beds: int
    occupied_beds: int
    total_beds: int
    occupancy_percentage: float
    patients_awaiting_beds: int
    patients_no_bed_required: int
    pending_transfers: int
    incoming_transfers: int
    outgoing_transfers: int
    urgent_transfers: int


class PriorityBreakdownItem(BaseModel):
    level: PriorityLevel
    label: str
    target_wait: str
    count: int
    percentage: int


class DepartmentOccupancyItem(BaseModel):
    id: uuid.UUID
    code: str
    department: str
    occupied: int
    total: int
    available: int
    status: Literal["normal", "high", "critical"]


class EquipmentItemResponse(BaseModel):
    id: uuid.UUID
    name: str
    category: str
    available: int
    in_use: int
    maintenance: int
    total: int


class StaffGroupResponse(BaseModel):
    id: uuid.UUID
    role: str
    unit: str
    on_duty: int
    total: int
    on_break: int


class QueueCaseResponse(BaseModel):
    id: uuid.UUID
    case_id: str
    priority: PriorityLevel
    complaint: str
    zone: str
    arrival_time: datetime
    wait_minutes: int
    status: str
    assigned_role: str
    is_synthetic: bool


class TransferResponse(BaseModel):
    id: uuid.UUID
    transfer_code: str
    direction: TransferDirection
    from_unit: str
    to_unit: str
    priority: PriorityLevel
    status: TransferStatus
    assigned_dispatcher_id: uuid.UUID | None = None
    assigned_dispatcher_name: str | None = None
    notes: str | None = None
    requested_at: datetime
    is_synthetic: bool


class ActivityEventResponse(BaseModel):
    id: uuid.UUID
    category: str
    summary: str
    actor: str
    tone: ActivityTone
    created_at: datetime
    is_synthetic: bool


class DashboardSummaryResponse(BaseModel):
    """Complete live dashboard payload assembled from PostgreSQL."""

    kpis: KpiSummary
    priority_distribution: list[PriorityBreakdownItem]
    bed_occupancy: list[DepartmentOccupancyItem]
    equipment: list[EquipmentItemResponse]
    staff: list[StaffGroupResponse]
    patient_queue: list[EncounterResponse]
    recent_activity: list[ActivityEventResponse]
    has_synthetic_data: bool
    generated_at: datetime
