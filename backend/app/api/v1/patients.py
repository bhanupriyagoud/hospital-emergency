"""Authenticated Patient and Encounter intake/queue routes."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import get_db
from app.models.enums import CaseStatus, HospitalRole, PriorityLevel
from app.models.user import User
from app.schemas.patient import (
    EncounterResponse,
    EncounterUpdateRequest,
    PatientEncounterCreateRequest,
    PatientEncounterCreateResponse,
    PatientResponse,
    RecentEncountersPageResponse,
)
from app.services.patient import (
    get_encounter_by_id,
    list_encounters,
    list_patients,
    list_recent_encounters,
    register_patient_and_encounter,
    update_encounter_versioned,
)

router = APIRouter(tags=["Patients & Encounters"])

INTAKE_ROLES = (
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.PHYSICIAN,
    HospitalRole.TRIAGE_NURSE,
    HospitalRole.ADMINISTRATOR,
)


@router.post(
    "/encounters",
    response_model=PatientEncounterCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new patient and linked emergency encounter",
)
def create_patient_encounter(
    payload: PatientEncounterCreateRequest,
    current_user: User = Depends(require_roles(*INTAKE_ROLES)),
    db: Session = Depends(get_db),
) -> PatientEncounterCreateResponse:
    return register_patient_and_encounter(db, payload, current_user)


@router.get(
    "/encounters",
    response_model=list[EncounterResponse],
    summary="List persisted emergency encounters joined with patient info",
)
def get_encounters(
    priority: PriorityLevel | None = Query(default=None),
    department: str | None = Query(default=None, max_length=120),
    encounter_status: CaseStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=120),
    active_only: bool = Query(default=True),
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[EncounterResponse]:
    return list_encounters(
        db,
        priority=priority,
        department=department,
        encounter_status=encounter_status,
        query=q,
        active_only=active_only,
        actor=current_user,
    )


@router.get(
    "/encounters/recent",
    response_model=RecentEncountersPageResponse,
    summary="List recently registered patients and encounters (paginated)",
)
def get_recent_encounters(
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=5, ge=1, le=50),
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> RecentEncountersPageResponse:
    return list_recent_encounters(db, query=q, page=page, page_size=page_size)


@router.get(
    "/encounters/{encounter_id}",
    response_model=EncounterResponse,
    summary="Fetch a single persisted encounter by UUID",
)
def get_encounter(
    encounter_id: uuid.UUID,
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> EncounterResponse:
    return get_encounter_by_id(db, encounter_id, actor=current_user)


@router.patch(
    "/encounters/{encounter_id}",
    response_model=EncounterResponse,
    summary="Update encounter with optimistic version locking (MED-08) and priority audit",
)
def patch_encounter(
    encounter_id: uuid.UUID,
    payload: EncounterUpdateRequest,
    current_user: User = Depends(require_roles(*INTAKE_ROLES)),
    db: Session = Depends(get_db),
) -> EncounterResponse:
    return update_encounter_versioned(db, encounter_id, payload, current_user)


@router.get(
    "/patients",
    response_model=list[PatientResponse],
    summary="List registered patient records",
)
def get_patients(
    q: str | None = Query(default=None, max_length=120),
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> list[PatientResponse]:
    return list_patients(db, query=q, actor=current_user)
