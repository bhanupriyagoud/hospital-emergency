"""Authenticated API routes for departments, beds, waiting list, discharge, transfer & history."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import get_db
from app.models.enums import BedStatus, HospitalRole
from app.models.user import User
from app.schemas.bed import (
    BedAllocationHistoryResponse,
    BedCreateRequest,
    BedDecisionResponse,
    BedHoldCreateRequest,
    BedHoldResponse,
    BedItemResponse,
    BedStatusUpdateRequest,
    BedSummaryResponse,
    BedUpdateRequest,
    SupervisorBedOverrideRequest,
    SupervisorOverrideResponse,
    DepartmentCreateRequest,
    DepartmentOccupancyDetailResponse,
    DepartmentUpdateRequest,
    DischargeRequest,
    DischargeResponse,
    TransferBedRequest,
    TransferBedResponse,
    WaitingListEntryResponse,
)
from app.services.beds import (
    cancel_waiting_entry,
    confirm_bed_hold,
    create_bed,
    create_department,
    delete_bed_if_safe,
    discharge_encounter,
    get_bed_summary,
    list_allocation_history,
    list_beds,
    list_departments_with_occupancy,
    list_waiting_list,
    mark_bed_not_required,
    place_bed_hold,
    release_bed,
    request_bed_availability,
    seed_sample_beds_if_empty,
    supervisor_override_bed,
    transfer_encounter_bed,
    update_bed_details,
    update_bed_status,
    update_department,
)

router = APIRouter(tags=["Bed Management"])

ALLOCATION_ROLES = (
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.PHYSICIAN,
    HospitalRole.TRIAGE_NURSE,
    HospitalRole.ADMINISTRATOR,
)

BED_ADMIN_ROLES = (
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.ADMINISTRATOR,
)


# Departments
@router.get("/departments", response_model=list[DepartmentOccupancyDetailResponse])
def get_departments(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[DepartmentOccupancyDetailResponse]:
    return list_departments_with_occupancy(db)


@router.post(
    "/departments",
    response_model=DepartmentOccupancyDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_department(
    payload: DepartmentCreateRequest,
    current_user: User = Depends(require_roles(*BED_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> DepartmentOccupancyDetailResponse:
    return create_department(db, payload, current_user)


@router.patch(
    "/departments/{dept_id}",
    response_model=DepartmentOccupancyDetailResponse,
)
def edit_department(
    dept_id: uuid.UUID,
    payload: DepartmentUpdateRequest,
    current_user: User = Depends(require_roles(*BED_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> DepartmentOccupancyDetailResponse:
    return update_department(db, dept_id, payload, current_user)


# Summary, Inventory & Maintenance
@router.get("/beds/summary", response_model=BedSummaryResponse)
def bed_summary(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> BedSummaryResponse:
    return get_bed_summary(db)


@router.get("/beds/inventory", response_model=list[BedItemResponse])
def get_bed_inventory(
    department: str | None = Query(default=None, max_length=120),
    bed_status: BedStatus | None = Query(default=None, alias="status"),
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[BedItemResponse]:
    return list_beds(db, department=department, bed_status=bed_status)


@router.post(
    "/beds/inventory",
    response_model=BedItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_bed(
    payload: BedCreateRequest,
    current_user: User = Depends(require_roles(*BED_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> BedItemResponse:
    return create_bed(db, payload, current_user)


@router.patch("/beds/{bed_id}/status", response_model=BedItemResponse)
def set_bed_status(
    bed_id: uuid.UUID,
    payload: BedStatusUpdateRequest,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> BedItemResponse:
    return update_bed_status(db, bed_id, payload, current_user)


@router.patch("/beds/{bed_id}", response_model=BedItemResponse)
def edit_bed(
    bed_id: uuid.UUID,
    payload: BedUpdateRequest,
    current_user: User = Depends(require_roles(*BED_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> BedItemResponse:
    return update_bed_details(db, bed_id, payload, current_user)


@router.delete("/beds/{bed_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_bed(
    bed_id: uuid.UUID,
    current_user: User = Depends(require_roles(*BED_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> None:
    delete_bed_if_safe(db, bed_id, current_user)


@router.post(
    "/beds/{bed_id}/override",
    response_model=SupervisorOverrideResponse,
    summary="Supervisor-only bed override with mandatory reason (never overrides occupied/held beds)",
)
def override_bed(
    bed_id: uuid.UUID,
    payload: SupervisorBedOverrideRequest,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> SupervisorOverrideResponse:
    return supervisor_override_bed(db, bed_id, payload, current_user)


@router.post("/beds/dev-seed-sample")
def dev_seed_beds(
    current_user: User = Depends(require_roles(*BED_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return seed_sample_beds_if_empty(db, current_user)


# Waiting List & History
@router.get("/beds/waiting-list", response_model=list[WaitingListEntryResponse])
def get_waiting_list(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[WaitingListEntryResponse]:
    return list_waiting_list(db)


@router.post(
    "/beds/waiting-list/{entry_id}/cancel",
    response_model=WaitingListEntryResponse,
)
def cancel_waiting_list_entry(
    entry_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> WaitingListEntryResponse:
    return cancel_waiting_entry(db, entry_id, current_user)


@router.get("/beds/history", response_model=list[BedAllocationHistoryResponse])
def get_allocation_history(
    limit: int = Query(default=50, ge=1, le=200),
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[BedAllocationHistoryResponse]:
    return list_allocation_history(db, limit=limit)


# Allocation, Hold, Confirm, Release, Discharge & Transfer
@router.post(
    "/encounters/{encounter_id}/bed-not-required",
    response_model=BedDecisionResponse,
)
def set_bed_not_required(
    encounter_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> BedDecisionResponse:
    return mark_bed_not_required(db, encounter_id, current_user)


@router.post(
    "/encounters/{encounter_id}/bed-request",
    response_model=BedDecisionResponse,
)
def check_bed_request(
    encounter_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> BedDecisionResponse:
    return request_bed_availability(db, encounter_id, current_user)


@router.post(
    "/encounters/{encounter_id}/bed-hold",
    response_model=BedHoldResponse,
    status_code=status.HTTP_201_CREATED,
)
def hold_bed(
    encounter_id: uuid.UUID,
    payload: BedHoldCreateRequest,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> BedHoldResponse:
    return place_bed_hold(db, encounter_id, payload, current_user)


@router.post("/bed-holds/{hold_id}/confirm", response_model=BedHoldResponse)
def confirm_hold(
    hold_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> BedHoldResponse:
    return confirm_bed_hold(db, hold_id, current_user)


@router.post("/beds/{bed_id}/release", response_model=BedItemResponse)
def release_bed_endpoint(
    bed_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> BedItemResponse:
    return release_bed(db, bed_id, current_user)


@router.post(
    "/encounters/{encounter_id}/discharge",
    response_model=DischargeResponse,
)
def discharge_patient(
    encounter_id: uuid.UUID,
    payload: DischargeRequest,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> DischargeResponse:
    return discharge_encounter(db, encounter_id, payload, current_user)


@router.post(
    "/encounters/{encounter_id}/transfer",
    response_model=TransferBedResponse,
)
def transfer_patient(
    encounter_id: uuid.UUID,
    payload: TransferBedRequest,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> TransferBedResponse:
    return transfer_encounter_bed(db, encounter_id, payload, current_user)
