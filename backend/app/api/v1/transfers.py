"""Authenticated API routes for atomic patient transfers (MED-06, MED-07)."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import get_db
from app.models.enums import HospitalRole, TransferStatus
from app.models.user import User
from app.schemas.transfer import AtomicTransferRequest, TransferRecordResponse
from app.services.transfers import (
    execute_atomic_transfer,
    get_transfer_detail,
    list_transfer_records,
)

router = APIRouter(prefix="/transfers", tags=["Atomic Transfers"])

TRANSFER_EXECUTE_ROLES = (
    HospitalRole.ADMINISTRATOR,
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.PHYSICIAN,
    HospitalRole.TRIAGE_NURSE,
)


@router.post(
    "/execute",
    response_model=TransferRecordResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Atomically transfer an encounter's bed and resource bundle (MED-06/MED-07)",
)
def execute_transfer(
    payload: AtomicTransferRequest,
    current_user: User = Depends(require_roles(*TRANSFER_EXECUTE_ROLES)),
    db: Session = Depends(get_db),
) -> TransferRecordResponse:
    return execute_atomic_transfer(db, payload, current_user)


@router.get(
    "/history",
    response_model=list[TransferRecordResponse],
    summary="List transfer history (filterable by status, encounter, or department)",
)
def transfer_history(
    transfer_status: TransferStatus | None = Query(default=None, alias="status"),
    encounter_id: uuid.UUID | None = Query(default=None),
    department: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=100, ge=1, le=200),
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[TransferRecordResponse]:
    return list_transfer_records(
        db,
        current_user,
        transfer_status=transfer_status,
        encounter_id=encounter_id,
        department=department,
        limit=limit,
    )


@router.get(
    "/{transfer_id}",
    response_model=TransferRecordResponse,
    summary="Fetch full details of a single patient transfer record",
)
def transfer_detail(
    transfer_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> TransferRecordResponse:
    return get_transfer_detail(db, transfer_id, current_user)
