"""Authenticated API routes for Staff Management and live Staff Availability."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import get_db
from app.models.enums import (
    HospitalRole,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.models.user import User
from app.schemas.staff import (
    CreateAdminAccountRequest,
    StaffMemberResponse,
    StaffRosterPageResponse,
    StaffUpdateRequest,
)
from app.services.staff import (
    approve_staff,
    create_admin_account,
    list_staff_roster,
    reject_staff,
    set_staff_active_state,
    update_staff_assignment,
)

router = APIRouter(prefix="/staff", tags=["Staff Management"])


@router.get("/roster", response_model=StaffRosterPageResponse)
def get_staff_roster(
    department: str | None = Query(default=None, max_length=120),
    role: HospitalRole | None = Query(default=None),
    availability: StaffAvailabilityStatus | None = Query(default=None),
    approval_status: StaffApprovalStatus | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> StaffRosterPageResponse:
    return list_staff_roster(
        db,
        current_user,
        department=department,
        role=role,
        availability=availability,
        approval_status=approval_status,
        query=q,
    )


@router.post("/{user_id}/approve", response_model=StaffMemberResponse)
def approve_staff_account(
    user_id: uuid.UUID,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> StaffMemberResponse:
    return approve_staff(db, user_id, current_user)


@router.post("/{user_id}/reject", response_model=StaffMemberResponse)
def reject_staff_account(
    user_id: uuid.UUID,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> StaffMemberResponse:
    return reject_staff(db, user_id, current_user)


@router.post("/{user_id}/activate", response_model=StaffMemberResponse)
def activate_staff_account(
    user_id: uuid.UUID,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> StaffMemberResponse:
    return set_staff_active_state(db, user_id, is_active=True, actor=current_user)


@router.post("/{user_id}/deactivate", response_model=StaffMemberResponse)
def deactivate_staff_account(
    user_id: uuid.UUID,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> StaffMemberResponse:
    return set_staff_active_state(db, user_id, is_active=False, actor=current_user)


@router.patch("/{user_id}", response_model=StaffMemberResponse)
def update_staff_member(
    user_id: uuid.UUID,
    payload: StaffUpdateRequest,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> StaffMemberResponse:
    return update_staff_assignment(db, user_id, payload, current_user)


@router.post("/admins", response_model=StaffMemberResponse, status_code=201)
def provision_additional_admin(
    payload: CreateAdminAccountRequest,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> StaffMemberResponse:
    return create_admin_account(db, payload, current_user)
