"""Authenticated API routes for atomic multi-resource bundle holds (MED-03, MED-04, MED-05)."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import get_db
from app.models.enums import HospitalRole, ResourceHoldStatus
from app.models.user import User
from app.schemas.resource_bundle import (
    ExpireOverdueBundlesResponse,
    ResourceBundleHoldRequest,
    ResourceBundleResponse,
)
from app.services.resource_bundles import (
    cancel_resource_bundle,
    confirm_resource_bundle,
    expire_overdue_resource_bundles,
    get_resource_bundle,
    hold_resource_bundle,
    list_resource_bundles,
)

router = APIRouter(prefix="/resource-bundles", tags=["Resource Bundles"])

ALLOCATION_ROLES = (
    HospitalRole.ADMINISTRATOR,
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.PHYSICIAN,
    HospitalRole.TRIAGE_NURSE,
)


@router.post(
    "/hold",
    response_model=ResourceBundleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Atomically match and hold bed + equipment + qualified staff (lowest IDs first)",
)
def request_bundle_hold(
    payload: ResourceBundleHoldRequest,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> ResourceBundleResponse:
    return hold_resource_bundle(db, payload, current_user)


@router.get(
    "",
    response_model=list[ResourceBundleResponse],
    summary="List resource bundle holds and reservations",
)
def get_bundles(
    encounter_id: uuid.UUID | None = Query(default=None),
    hold_status: ResourceHoldStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[ResourceBundleResponse]:
    return list_resource_bundles(
        db, current_user, encounter_id=encounter_id, hold_status=hold_status
    )


@router.get(
    "/{bundle_id}",
    response_model=ResourceBundleResponse,
    summary="Fetch details of a resource bundle hold",
)
def get_bundle_detail(
    bundle_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> ResourceBundleResponse:
    return get_resource_bundle(db, bundle_id, current_user)


@router.post(
    "/{bundle_id}/confirm",
    response_model=ResourceBundleResponse,
    summary="Confirm an active resource hold (rejects & releases expired holds with HTTP 409)",
)
def confirm_bundle(
    bundle_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> ResourceBundleResponse:
    return confirm_resource_bundle(db, bundle_id, current_user)


@router.post(
    "/{bundle_id}/cancel",
    response_model=ResourceBundleResponse,
    summary="Cancel an active resource hold and release all resources",
)
def cancel_bundle(
    bundle_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> ResourceBundleResponse:
    return cancel_resource_bundle(db, bundle_id, current_user)


@router.post(
    "/expire-overdue",
    response_model=ExpireOverdueBundlesResponse,
    summary="Expire all overdue resource holds using the application clock",
)
def expire_overdue(
    current_user: User = Depends(require_roles(*ALLOCATION_ROLES)),
    db: Session = Depends(get_db),
) -> ExpireOverdueBundlesResponse:
    return expire_overdue_resource_bundles(db, commit=True, actor=current_user)
