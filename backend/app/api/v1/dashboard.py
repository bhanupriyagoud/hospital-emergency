"""Authenticated dashboard and hospital operational resource routes."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import get_db
from app.models.enums import HospitalRole, PriorityLevel
from app.models.user import User
from app.schemas.admin import TransferCreateRequest, TransferUpdateRequest
from app.schemas.dashboard import (
    ActivityEventResponse,
    DashboardSummaryResponse,
    DepartmentOccupancyItem,
    EquipmentItemResponse,
    QueueCaseResponse,
    StaffGroupResponse,
    TransferResponse,
)
from app.services.admin import create_transfer_request, update_transfer_request
from app.services.dashboard import (
    get_dashboard_summary,
    list_bed_occupancy,
    list_equipment,
    list_patient_queue,
    list_recent_activity,
    list_staff,
    list_transfers,
)

router = APIRouter(tags=["Operations"])

AUDIT_ROLES = (
    HospitalRole.ADMINISTRATOR,
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.PHYSICIAN,
)

TRANSFER_OPS_ROLES = (
    HospitalRole.ADMINISTRATOR,
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.AMBULANCE_DISPATCHER,
)


@router.get(
    "/dashboard/summary",
    response_model=DashboardSummaryResponse,
    summary="Aggregated dashboard KPIs and operational panels",
)
def dashboard_summary(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    return get_dashboard_summary(db)


@router.get(
    "/cases",
    response_model=list[QueueCaseResponse],
    summary="Active emergency patient queue",
)
def patient_queue(
    priority: PriorityLevel | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[QueueCaseResponse]:
    return list_patient_queue(db, priority=priority, query=q)


@router.get(
    "/beds",
    response_model=list[DepartmentOccupancyItem],
    summary="Bed occupancy by department",
)
def bed_occupancy(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[DepartmentOccupancyItem]:
    return list_bed_occupancy(db)


@router.get(
    "/equipment",
    response_model=list[EquipmentItemResponse],
    summary="Critical equipment availability",
)
def equipment_availability(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[EquipmentItemResponse]:
    return list_equipment(db)


@router.get(
    "/staff",
    response_model=list[StaffGroupResponse],
    summary="Active staff availability by role group",
)
def staff_availability(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[StaffGroupResponse]:
    return list_staff(db)


@router.get(
    "/transfers",
    response_model=list[TransferResponse],
    summary="Patient transfer requests",
)
def patient_transfers(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[TransferResponse]:
    return list_transfers(db)


@router.post(
    "/transfers",
    response_model=TransferResponse,
    status_code=201,
    summary="Create a patient transfer request",
)
def add_patient_transfer(
    payload: TransferCreateRequest,
    current_user: User = Depends(require_roles(*TRANSFER_OPS_ROLES)),
    db: Session = Depends(get_db),
) -> TransferResponse:
    return create_transfer_request(db, payload, current_user)


@router.patch(
    "/transfers/{transfer_id}",
    response_model=TransferResponse,
    summary="Update patient transfer status or assign dispatcher",
)
def edit_patient_transfer(
    transfer_id: uuid.UUID,
    payload: TransferUpdateRequest,
    current_user: User = Depends(require_roles(*TRANSFER_OPS_ROLES)),
    db: Session = Depends(get_db),
) -> TransferResponse:
    return update_transfer_request(db, transfer_id, payload, current_user)


@router.get(
    "/activity",
    response_model=list[ActivityEventResponse],
    summary="Operational audit history (privileged roles only)",
)
def operational_activity(
    limit: int = Query(default=25, ge=1, le=100),
    _current_user: User = Depends(require_roles(*AUDIT_ROLES)),
    db: Session = Depends(get_db),
) -> list[ActivityEventResponse]:
    return list_recent_activity(db, limit=limit)
