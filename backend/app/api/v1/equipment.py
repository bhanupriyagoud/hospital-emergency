"""Authenticated API routes for medical equipment, assignments, maintenance, consumables & audit."""

from datetime import date
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import get_db
from app.models.enums import EquipmentRequestStatus, EquipmentStatus, HospitalRole
from app.models.user import User
from app.schemas.equipment_requests import (
    CategoryAvailabilityResponse,
    EquipmentConditionReturnPayload,
    EquipmentRequestAssignPayload,
    EquipmentRequestCreatePayload,
    EquipmentRequestResponse,
    EquipmentRequestReviewPayload,
)
from app.services.equipment_requests import (
    approve_equipment_request,
    assign_device_for_request,
    cancel_equipment_request,
    create_equipment_request,
    get_category_availability,
    list_equipment_requests,
    reject_equipment_request,
    return_device_with_condition,
)
from app.schemas.equipment import (
    ConsumableCreateRequest,
    ConsumableStockResponse,
    ConsumableUpdateRequest,
    EquipmentAlertItem,
    EquipmentAssignRequest,
    EquipmentAssignmentResponse,
    EquipmentAuditHistoryResponse,
    EquipmentCategoryCreateRequest,
    EquipmentCategoryResponse,
    EquipmentDetailResponse,
    EquipmentDeviceCreateRequest,
    EquipmentDeviceResponse,
    EquipmentDeviceUpdateRequest,
    EquipmentInspectionRequest,
    EquipmentReturnRequest,
    EquipmentSummaryResponse,
    MaintenanceCreateRequest,
    MaintenanceRecordResponse,
    MaintenanceUpdateRequest,
)
from app.services.equipment import (
    assign_device,
    clear_inspection,
    create_category,
    create_consumable,
    create_device,
    create_maintenance_record,
    get_device_detail,
    get_equipment_summary,
    list_assignments,
    list_audit_history,
    list_categories,
    list_consumables,
    list_devices,
    list_equipment_alerts,
    list_maintenance_records,
    return_device,
    seed_sample_equipment_if_empty,
    update_consumable,
    update_device,
    update_maintenance_record,
)

router = APIRouter(prefix="/equipment", tags=["Equipment Management"])

EQUIPMENT_OPS_ROLES = (
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.PHYSICIAN,
    HospitalRole.TRIAGE_NURSE,
    HospitalRole.SUPPLY_MANAGER,
    HospitalRole.ADMINISTRATOR,
)

EQUIPMENT_ADMIN_ROLES = (
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.SUPPLY_MANAGER,
    HospitalRole.ADMINISTRATOR,
)


@router.get("/summary", response_model=EquipmentSummaryResponse)
def equipment_summary(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentSummaryResponse:
    return get_equipment_summary(db)


@router.get("/categories", response_model=list[EquipmentCategoryResponse])
def get_categories(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[EquipmentCategoryResponse]:
    return list_categories(db)


@router.post(
    "/categories",
    response_model=EquipmentCategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_category(
    payload: EquipmentCategoryCreateRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentCategoryResponse:
    return create_category(db, payload, current_user)


@router.get("/devices", response_model=list[EquipmentDeviceResponse])
def get_devices(
    q: str | None = Query(default=None, max_length=120),
    department: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=80),
    device_status: EquipmentStatus | None = Query(default=None, alias="status"),
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[EquipmentDeviceResponse]:
    return list_devices(
        db,
        query=q,
        department=department,
        category=category,
        device_status=device_status,
    )


@router.post(
    "/devices",
    response_model=EquipmentDeviceResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_device(
    payload: EquipmentDeviceCreateRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentDeviceResponse:
    return create_device(db, payload, current_user)


@router.get("/devices/{device_id}", response_model=EquipmentDetailResponse)
def device_detail(
    device_id: uuid.UUID,
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentDetailResponse:
    return get_device_detail(db, device_id)


@router.patch("/devices/{device_id}", response_model=EquipmentDeviceResponse)
def edit_device(
    device_id: uuid.UUID,
    payload: EquipmentDeviceUpdateRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentDeviceResponse:
    return update_device(db, device_id, payload, current_user)


@router.post(
    "/devices/{device_id}/assign",
    response_model=EquipmentAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_equipment(
    device_id: uuid.UUID,
    payload: EquipmentAssignRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_OPS_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentAssignmentResponse:
    return assign_device(db, device_id, payload, current_user)


@router.post(
    "/devices/{device_id}/return",
    response_model=EquipmentDeviceResponse,
)
def return_equipment(
    device_id: uuid.UUID,
    payload: EquipmentReturnRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_OPS_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentDeviceResponse:
    return return_device(db, device_id, payload, current_user)


@router.post(
    "/devices/{device_id}/inspect",
    response_model=EquipmentDeviceResponse,
)
def inspect_equipment(
    device_id: uuid.UUID,
    payload: EquipmentInspectionRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_OPS_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentDeviceResponse:
    return clear_inspection(db, device_id, payload, current_user)


@router.get("/assignments", response_model=list[EquipmentAssignmentResponse])
def get_assignments(
    active_only: bool = Query(default=False),
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[EquipmentAssignmentResponse]:
    return list_assignments(db, active_only=active_only)


@router.get("/maintenance", response_model=list[MaintenanceRecordResponse])
def get_maintenance(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[MaintenanceRecordResponse]:
    return list_maintenance_records(db)


@router.post(
    "/maintenance",
    response_model=MaintenanceRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
def schedule_maintenance(
    payload: MaintenanceCreateRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_OPS_ROLES)),
    db: Session = Depends(get_db),
) -> MaintenanceRecordResponse:
    return create_maintenance_record(db, payload, current_user)


@router.patch(
    "/maintenance/{record_id}",
    response_model=MaintenanceRecordResponse,
)
def edit_maintenance(
    record_id: uuid.UUID,
    payload: MaintenanceUpdateRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_OPS_ROLES)),
    db: Session = Depends(get_db),
) -> MaintenanceRecordResponse:
    return update_maintenance_record(db, record_id, payload, current_user)


@router.get("/consumables", response_model=list[ConsumableStockResponse])
def get_consumables(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[ConsumableStockResponse]:
    return list_consumables(db)


@router.post(
    "/consumables",
    response_model=ConsumableStockResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_consumable(
    payload: ConsumableCreateRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ConsumableStockResponse:
    return create_consumable(db, payload, current_user)


@router.patch(
    "/consumables/{item_id}",
    response_model=ConsumableStockResponse,
)
def edit_consumable(
    item_id: uuid.UUID,
    payload: ConsumableUpdateRequest,
    current_user: User = Depends(require_roles(*EQUIPMENT_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ConsumableStockResponse:
    return update_consumable(db, item_id, payload, current_user)


@router.get("/alerts", response_model=list[EquipmentAlertItem])
def get_alerts(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[EquipmentAlertItem]:
    return list_equipment_alerts(db)


@router.get("/history", response_model=list[EquipmentAuditHistoryResponse])
def get_history(
    q: str | None = Query(default=None, max_length=120),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=120, ge=1, le=300),
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[EquipmentAuditHistoryResponse]:
    return list_audit_history(
        db, query=q, date_from=date_from, date_to=date_to, limit=limit
    )


@router.post("/dev-seed-sample")
def dev_seed_equipment(
    current_user: User = Depends(require_roles(*EQUIPMENT_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return seed_sample_equipment_if_empty(db, current_user)


# Gallery Real-Time Availability, Requests & Condition Return
@router.get("/availability", response_model=CategoryAvailabilityResponse)
def category_availability(
    category: str = Query(min_length=2, max_length=80),
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> CategoryAvailabilityResponse:
    return get_category_availability(db, category)


@router.get("/requests", response_model=list[EquipmentRequestResponse])
def get_requests(
    mine_only: bool = Query(default=False),
    req_status: EquipmentRequestStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[EquipmentRequestResponse]:
    return list_equipment_requests(
        db, current_user, mine_only=mine_only, req_status=req_status
    )


@router.post(
    "/requests",
    response_model=EquipmentRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_request(
    payload: EquipmentRequestCreatePayload,
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentRequestResponse:
    return create_equipment_request(db, payload, current_user)


@router.post(
    "/requests/{request_id}/approve",
    response_model=EquipmentRequestResponse,
)
def approve_request(
    request_id: uuid.UUID,
    payload: EquipmentRequestReviewPayload,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> EquipmentRequestResponse:
    return approve_equipment_request(db, request_id, payload, current_user)


@router.post(
    "/requests/{request_id}/reject",
    response_model=EquipmentRequestResponse,
)
def reject_request(
    request_id: uuid.UUID,
    payload: EquipmentRequestReviewPayload,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> EquipmentRequestResponse:
    return reject_equipment_request(db, request_id, payload, current_user)


@router.post(
    "/requests/{request_id}/cancel",
    response_model=EquipmentRequestResponse,
)
def cancel_request(
    request_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentRequestResponse:
    return cancel_equipment_request(db, request_id, current_user)


@router.post(
    "/requests/{request_id}/assign",
    response_model=EquipmentRequestResponse,
)
def assign_for_request(
    request_id: uuid.UUID,
    payload: EquipmentRequestAssignPayload,
    current_user: User = Depends(require_roles(*EQUIPMENT_OPS_ROLES)),
    db: Session = Depends(get_db),
) -> EquipmentRequestResponse:
    return assign_device_for_request(db, request_id, payload, current_user)


@router.post("/devices/{device_id}/condition-return")
def condition_return(
    device_id: uuid.UUID,
    payload: EquipmentConditionReturnPayload,
    current_user: User = Depends(require_roles(*EQUIPMENT_OPS_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    return return_device_with_condition(db, device_id, payload, current_user)
