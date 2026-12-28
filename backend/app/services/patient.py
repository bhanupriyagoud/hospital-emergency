"""Patient and Encounter registration and query services."""

from datetime import datetime, timezone
import secrets
import uuid

from math import ceil

from fastapi import HTTPException, status
from sqlalchemy import case, desc, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.bed import Bed, BedHold, BedWaitingListEntry
from app.models.enums import (
    ActivityTone,
    BedAllocationStatus,
    BedHoldStatus,
    BedRequirement,
    CaseStatus,
    HospitalRole,
    PriorityLevel,
)
from app.models.governance import PriorityChangeRecord
from app.models.operations import Department, OperationalActivity
from app.models.patient import Encounter, Patient
from app.models.user import User
from app.schemas.patient import (
    EncounterResponse,
    EncounterUpdateRequest,
    PatientEncounterCreateRequest,
    PatientEncounterCreateResponse,
    PatientResponse,
    RecentEncountersPageResponse,
)
from app.services.auth import ROLE_LABELS
from app.services.outbox import enqueue_outbox_event

PRIORITY_RANK: dict[PriorityLevel, int] = {
    PriorityLevel.P1: 1,
    PriorityLevel.P2: 2,
    PriorityLevel.P3: 3,
    PriorityLevel.P4: 4,
}

OVERSIGHT_ROLES: frozenset[HospitalRole] = frozenset(
    {HospitalRole.ADMINISTRATOR, HospitalRole.EMERGENCY_COORDINATOR}
)


def priority_rank_expr(column):
    """Explicit SQL CASE priority ranking (P1=1 .. P4=4), never string sorting."""
    return case(
        (column == PriorityLevel.P1, 1),
        (column == PriorityLevel.P2, 2),
        (column == PriorityLevel.P3, 3),
        (column == PriorityLevel.P4, 4),
        else_=99,
    )


def get_scoped_department(actor: User | None) -> str | None:
    """Return lowercase assigned department for scoped staff, or None for oversight roles."""
    if actor is None or actor.role in OVERSIGHT_ROLES:
        return None
    dept = (actor.department or "").strip().lower()
    if not dept or dept == "administration":
        return None
    return dept


def assert_department_access(actor: User | None, department_name: str) -> None:
    """Raise 403 without exposing patient info when department access is unauthorized."""
    scoped = get_scoped_department(actor)
    if scoped is not None and scoped != department_name.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are not authorized for this department.",
        )

ENCOUNTER_STATUS_LABELS: dict[CaseStatus, str] = {
    CaseStatus.INCOMING_EMS: "Incoming EMS",
    CaseStatus.TRIAGED: "Triaged",
    CaseStatus.AWAITING_BED: "Awaiting Bed",
    CaseStatus.IN_TREATMENT: "In Treatment",
    CaseStatus.DISCHARGED: "Discharged",
    CaseStatus.TRANSFERRED: "Transferred",
}

BED_REQUIREMENT_LABELS: dict[BedRequirement, str] = {
    BedRequirement.UNDECIDED: "Pending Decision",
    BedRequirement.REQUIRED: "Required",
    BedRequirement.NOT_REQUIRED: "Not Required",
}

BED_ALLOCATION_LABELS: dict[BedAllocationStatus, str] = {
    BedAllocationStatus.NONE: "Not Started",
    BedAllocationStatus.NOT_REQUIRED: "Not Required",
    BedAllocationStatus.AWAITING_BED: "Awaiting Bed",
    BedAllocationStatus.HELD: "Temporarily Held",
    BedAllocationStatus.ASSIGNED: "Assigned",
    BedAllocationStatus.RELEASED: "Released",
}

ACTIVE_ENCOUNTER_STATUSES = (
    CaseStatus.INCOMING_EMS,
    CaseStatus.TRIAGED,
    CaseStatus.AWAITING_BED,
    CaseStatus.IN_TREATMENT,
)


def _compute_wait_minutes(arrived_at: datetime, now: datetime) -> int:
    ts = arrived_at if arrived_at.tzinfo else arrived_at.replace(tzinfo=timezone.utc)
    return max(0, int((now - ts).total_seconds())) // 60


def _generate_code(prefix: str) -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = secrets.token_hex(2).upper()
    return f"{prefix}-{date_part}-{suffix}"


def _to_patient_response(patient: Patient) -> PatientResponse:
    return PatientResponse(
        id=patient.id,
        patient_code=patient.patient_code,
        full_name=patient.full_name,
        age=patient.age,
        gender=patient.gender,
        contact_number=patient.contact_number,
        address=patient.address,
        registered_at=patient.registered_at,
        is_synthetic=patient.is_synthetic_seed,
    )


def _load_bed_context(
    db: Session,
    encounters: list[Encounter],
) -> tuple[dict[uuid.UUID, Bed], dict[uuid.UUID, BedHold]]:
    if not encounters:
        return {}, {}
    bed_ids = {e.assigned_bed_id for e in encounters if e.assigned_bed_id}
    enc_ids = [e.id for e in encounters]
    active_holds = (
        db.execute(
            select(BedHold).where(
                BedHold.encounter_id.in_(enc_ids),
                BedHold.status == BedHoldStatus.ACTIVE,
            )
        )
        .scalars()
        .all()
    )
    hold_by_enc = {h.encounter_id: h for h in active_holds}
    bed_ids.update(h.bed_id for h in active_holds)
    beds_by_id: dict[uuid.UUID, Bed] = {}
    if bed_ids:
        beds = db.execute(select(Bed).where(Bed.id.in_(bed_ids))).scalars().all()
        beds_by_id = {b.id: b for b in beds}
    return beds_by_id, hold_by_enc


def _to_encounter_response(
    encounter: Encounter,
    now: datetime,
    *,
    beds_by_id: dict[uuid.UUID, Bed] | None = None,
    hold_by_enc: dict[uuid.UUID, BedHold] | None = None,
) -> EncounterResponse:
    active_hold = hold_by_enc.get(encounter.id) if hold_by_enc else None
    bed_id = encounter.assigned_bed_id or (active_hold.bed_id if active_hold else None)
    bed_obj = beds_by_id.get(bed_id) if (beds_by_id and bed_id) else None
    hold_exp = None
    if active_hold:
        hold_exp = (
            active_hold.expires_at
            if active_hold.expires_at.tzinfo
            else active_hold.expires_at.replace(tzinfo=timezone.utc)
        )

    return EncounterResponse(
        id=encounter.id,
        encounter_code=encounter.encounter_code,
        patient_id=encounter.patient_id,
        patient_code=encounter.patient.patient_code,
        patient_name=encounter.patient.full_name,
        age=encounter.patient.age,
        gender=encounter.patient.gender,
        contact_number=encounter.patient.contact_number,
        address=encounter.patient.address,
        department=encounter.department,
        chief_complaint=encounter.chief_complaint,
        required_bed_category=encounter.required_bed_category,
        required_equipment=encounter.required_equipment,
        registered_at=encounter.patient.registered_at,
        arrived_at=encounter.arrived_at,
        wait_minutes=_compute_wait_minutes(encounter.arrived_at, now),
        status=encounter.status,
        status_label=ENCOUNTER_STATUS_LABELS.get(
            encounter.status, encounter.status.value
        ),
        triage_priority=encounter.triage_priority,
        bed_requirement=encounter.bed_requirement,
        bed_requirement_label=BED_REQUIREMENT_LABELS.get(
            encounter.bed_requirement, encounter.bed_requirement.value
        ),
        bed_allocation_status=encounter.bed_allocation_status,
        bed_allocation_status_label=BED_ALLOCATION_LABELS.get(
            encounter.bed_allocation_status, encounter.bed_allocation_status.value
        ),
        assigned_bed_id=encounter.assigned_bed_id,
        assigned_bed_code=bed_obj.bed_code if bed_obj else None,
        active_hold_id=active_hold.id if active_hold else None,
        hold_expires_at=hold_exp,
        version=int(getattr(encounter, "version", 1) or 1),
        is_synthetic=encounter.is_synthetic_seed or encounter.patient.is_synthetic_seed,
    )


def register_patient_and_encounter(
    db: Session,
    payload: PatientEncounterCreateRequest,
    actor: User,
) -> PatientEncounterCreateResponse:
    """Persist a new Patient, linked Encounter, and non-PII activity entry atomically."""
    now = datetime.now(timezone.utc)

    # Link department FK when the submitted department matches an existing row.
    matched_dept = db.execute(
        select(Department).where(
            or_(
                func.lower(Department.name) == payload.department.lower(),
                func.lower(Department.code) == payload.department.lower(),
            )
        )
    ).scalar_one_or_none()

    try:
        patient = Patient(
            patient_code=_generate_code("PAT"),
            full_name=payload.full_name,
            age=payload.age,
            gender=payload.gender,
            contact_number=payload.contact_number,
            address=payload.address,
            registered_at=now,
            created_by_user_id=actor.id,
            is_synthetic_seed=False,
        )
        db.add(patient)
        db.flush()

        encounter = Encounter(
            encounter_code=_generate_code("ENC"),
            patient_id=patient.id,
            department=matched_dept.name if matched_dept else payload.department,
            department_id=matched_dept.id if matched_dept else None,
            chief_complaint=payload.chief_complaint,
            required_bed_category=(
                payload.required_bed_category.strip()
                if payload.required_bed_category and payload.required_bed_category.strip()
                else None
            ),
            required_equipment=(
                payload.required_equipment.strip()
                if payload.required_equipment and payload.required_equipment.strip()
                else None
            ),
            arrived_at=now,
            status=payload.status,
            triage_priority=payload.triage_priority,
            registered_by_user_id=actor.id,
            is_synthetic_seed=False,
        )
        db.add(encounter)
        db.flush()

        tone = (
            ActivityTone.CRITICAL
            if payload.triage_priority == PriorityLevel.P1
            else ActivityTone.WARNING
            if payload.triage_priority == PriorityLevel.P2
            else ActivityTone.INFO
        )
        # Log only non-PII operational identifiers (never patient name/phone/address).
        db.add(
            OperationalActivity(
                category="Encounter",
                summary=(
                    f"Registered {encounter.encounter_code} ({patient.patient_code}) "
                    f"in {encounter.department} with priority {encounter.triage_priority.value}."
                ),
                actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
                tone=tone,
                actor_user_id=actor.id,
                is_synthetic_seed=False,
            )
        )
        enqueue_outbox_event(
            db,
            event_type="encounter.registered",
            aggregate_type="encounter",
            aggregate_id=encounter.id,
            department=encounter.department,
            aggregate_version=encounter.version,
            payload={
                "encounter_code": encounter.encounter_code,
                "patient_code": patient.patient_code,
                "department": encounter.department,
                "triage_priority": encounter.triage_priority.value,
                "status": encounter.status.value,
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A duplicate patient or encounter identifier occurred. Please retry.",
        ) from exc

    db.refresh(patient)
    db.refresh(encounter)
    encounter.patient = patient

    return PatientEncounterCreateResponse(
        patient=_to_patient_response(patient),
        encounter=_to_encounter_response(encounter, now),
    )


def list_encounters(
    db: Session,
    *,
    priority: PriorityLevel | None = None,
    department: str | None = None,
    encounter_status: CaseStatus | None = None,
    query: str | None = None,
    active_only: bool = True,
    actor: User | None = None,
) -> list[EncounterResponse]:
    """Retrieve encounters sorted deterministically by (priority_rank, arrived_at, encounter_code, id)."""
    scoped_dept = get_scoped_department(actor)
    if scoped_dept and department and department.strip().lower() != scoped_dept:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are not authorized for this department.",
        )

    stmt = (
        select(Encounter)
        .join(Patient, Encounter.patient_id == Patient.id)
        .options(joinedload(Encounter.patient))
    )

    if scoped_dept:
        stmt = stmt.where(func.lower(Encounter.department) == scoped_dept)
    if active_only:
        stmt = stmt.where(Encounter.status.in_(ACTIVE_ENCOUNTER_STATUSES))
    if priority is not None:
        stmt = stmt.where(Encounter.triage_priority == priority)
    if encounter_status is not None:
        stmt = stmt.where(Encounter.status == encounter_status)
    if department and department.strip():
        stmt = stmt.where(
            func.lower(Encounter.department) == department.strip().lower()
        )
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                Encounter.encounter_code.ilike(pattern),
                Patient.patient_code.ilike(pattern),
                Patient.full_name.ilike(pattern),
                Encounter.department.ilike(pattern),
                Encounter.chief_complaint.ilike(pattern),
            )
        )

    stmt = stmt.order_by(
        priority_rank_expr(Encounter.triage_priority),
        Encounter.arrived_at.asc(),
        Encounter.encounter_code.asc(),
        Encounter.id.asc(),
    )
    rows = list(db.execute(stmt).scalars().unique().all())
    beds_by_id, hold_by_enc = _load_bed_context(db, rows)
    now = datetime.now(timezone.utc)
    return [
        _to_encounter_response(row, now, beds_by_id=beds_by_id, hold_by_enc=hold_by_enc)
        for row in rows
    ]


def list_recent_encounters(
    db: Session,
    *,
    query: str | None = None,
    page: int = 1,
    page_size: int = 5,
) -> RecentEncountersPageResponse:
    """Return paginated patient registrations ordered newest-first."""
    base_stmt = (
        select(Encounter)
        .join(Patient, Encounter.patient_id == Patient.id)
    )
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        base_stmt = base_stmt.where(
            or_(
                Patient.patient_code.ilike(pattern),
                Patient.full_name.ilike(pattern),
                Patient.contact_number.ilike(pattern),
                Encounter.encounter_code.ilike(pattern),
                Encounter.department.ilike(pattern),
            )
        )

    total = int(
        db.execute(select(func.count()).select_from(base_stmt.subquery())).scalar_one()
    )
    total_pages = max(1, ceil(total / page_size)) if total > 0 else 1
    safe_page = min(page, total_pages)
    offset = (safe_page - 1) * page_size

    rows = list(
        db.execute(
            base_stmt.options(joinedload(Encounter.patient))
            .order_by(desc(Patient.registered_at), desc(Encounter.arrived_at))
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .unique()
        .all()
    )
    beds_by_id, hold_by_enc = _load_bed_context(db, rows)
    now = datetime.now(timezone.utc)
    return RecentEncountersPageResponse(
        items=[
            _to_encounter_response(
                row, now, beds_by_id=beds_by_id, hold_by_enc=hold_by_enc
            )
            for row in rows
        ],
        total=total,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_encounter_by_id(
    db: Session,
    encounter_id: uuid.UUID,
    *,
    actor: User | None = None,
) -> EncounterResponse:
    """Return a single persisted encounter after enforcing department access (MED-10)."""
    encounter = (
        db.execute(
            select(Encounter)
            .options(joinedload(Encounter.patient))
            .where(Encounter.id == encounter_id)
        )
        .scalars()
        .unique()
        .one_or_none()
    )
    if encounter is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Encounter not found.",
        )
    assert_department_access(actor, encounter.department)
    beds_by_id, hold_by_enc = _load_bed_context(db, [encounter])
    return _to_encounter_response(
        encounter,
        datetime.now(timezone.utc),
        beds_by_id=beds_by_id,
        hold_by_enc=hold_by_enc,
    )


def update_encounter_versioned(
    db: Session,
    encounter_id: uuid.UUID,
    payload: EncounterUpdateRequest,
    actor: User,
) -> EncounterResponse:
    """Atomically update an encounter with optimistic version locking (MED-08) and priority audit (MED-01)."""
    encounter = (
        db.execute(
            select(Encounter)
            .options(joinedload(Encounter.patient))
            .where(Encounter.id == encounter_id)
        )
        .scalars()
        .unique()
        .one_or_none()
    )
    if encounter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Encounter not found.")

    assert_department_access(actor, encounter.department)

    if encounter.version != payload.version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Stale version conflict: current version is {encounter.version}, submitted {payload.version}.",
        )

    values: dict[str, object] = {
        "version": Encounter.version + 1,
        "updated_at": datetime.now(timezone.utc),
    }
    previous_priority = encounter.triage_priority
    priority_changed = (
        payload.triage_priority is not None
        and payload.triage_priority != previous_priority
    )
    if priority_changed:
        reason = (payload.priority_reason or "").strip()
        if not reason:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A reason is required when changing triage priority.",
            )
        values["triage_priority"] = payload.triage_priority

    if payload.status is not None:
        values["status"] = payload.status
    if payload.department is not None:
        values["department"] = payload.department.strip()
    if payload.chief_complaint is not None:
        values["chief_complaint"] = payload.chief_complaint.strip() or None

    # Atomic conditional UPDATE guarantees only one concurrent writer wins.
    result = db.execute(
        update(Encounter)
        .where(Encounter.id == encounter_id, Encounter.version == payload.version)
        .values(**values)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflict: this encounter was updated by another user. Refresh and retry.",
        )

    if priority_changed and payload.triage_priority is not None:
        db.add(
            PriorityChangeRecord(
                encounter_id=encounter.id,
                old_priority=previous_priority,
                new_priority=payload.triage_priority,
                reason=(payload.priority_reason or "").strip(),
                changed_by_user_id=actor.id,
            )
        )
        wl_entry = db.execute(
            select(BedWaitingListEntry).where(BedWaitingListEntry.encounter_id == encounter.id)
        ).scalar_one_or_none()
        if wl_entry is not None:
            wl_entry.clinical_priority = payload.triage_priority
        db.add(
            OperationalActivity(
                category="Priority",
                summary=(
                    f"Updated priority for {encounter.encounter_code}: "
                    f"{previous_priority.value} -> {payload.triage_priority.value}."
                ),
                actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
                tone=ActivityTone.WARNING,
                actor_user_id=actor.id,
                is_synthetic_seed=False,
            )
        )
        enqueue_outbox_event(
            db,
            event_type="encounter.priority_changed",
            aggregate_type="encounter",
            aggregate_id=encounter.id,
            department=(payload.department.strip() if payload.department else encounter.department),
            aggregate_version=payload.version + 1,
            payload={
                "encounter_code": encounter.encounter_code,
                "old_priority": previous_priority.value,
                "new_priority": payload.triage_priority.value,
                "status": (payload.status.value if payload.status else encounter.status.value),
            },
        )
    else:
        db.add(
            OperationalActivity(
                category="Encounter",
                summary=f"Updated {encounter.encounter_code} (v{payload.version} -> v{payload.version + 1}).",
                actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
                tone=ActivityTone.INFO,
                actor_user_id=actor.id,
                is_synthetic_seed=False,
            )
        )
        enqueue_outbox_event(
            db,
            event_type="encounter.status_changed",
            aggregate_type="encounter",
            aggregate_id=encounter.id,
            department=(payload.department.strip() if payload.department else encounter.department),
            aggregate_version=payload.version + 1,
            payload={
                "encounter_code": encounter.encounter_code,
                "status": (payload.status.value if payload.status else encounter.status.value),
            },
        )

    db.commit()
    return get_encounter_by_id(db, encounter_id, actor=actor)


def list_patients(
    db: Session,
    *,
    query: str | None = None,
    actor: User | None = None,
) -> list[PatientResponse]:
    """List registered patients scoped to the caller's department when applicable (MED-10)."""
    scoped_dept = get_scoped_department(actor)
    stmt = select(Patient)
    if scoped_dept:
        stmt = (
            stmt.join(Encounter, Encounter.patient_id == Patient.id)
            .where(func.lower(Encounter.department) == scoped_dept)
            .distinct()
        )
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                Patient.patient_code.ilike(pattern),
                Patient.full_name.ilike(pattern),
            )
        )
    stmt = stmt.order_by(Patient.registered_at.desc())
    rows = db.execute(stmt).scalars().all()
    return [_to_patient_response(row) for row in rows]
