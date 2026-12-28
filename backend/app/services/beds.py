"""Complete concurrency-safe hospital bed allocation, waiting list, discharge & transfer service.

Security & Integrity:
- All hold, confirm, release, discharge, and transfer operations run inside
  atomic SQLAlchemy transactions with row-level locks (`FOR UPDATE` on PostgreSQL).
- Unique constraint on `beds.current_encounter_id` prevents double-assignment
  even under simultaneous requests.
- Clinical priority is strictly copied from the staff-assigned `triage_priority`
  and never inferred from patient names or registration order.
"""

from datetime import datetime, timedelta, timezone
import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.bed import (
    Bed,
    BedAllocationHistory,
    BedHold,
    BedWaitingListEntry,
)
from app.models.enums import (
    ActivityTone,
    BedAllocationStatus,
    BedHoldStatus,
    BedRequirement,
    BedStatus,
    CaseStatus,
    PriorityLevel,
    TransferDirection,
    TransferStatus,
    WaitingListStatus,
)
from app.models.governance import SupervisorOverrideAudit
from app.models.operations import Department, OperationalActivity, PatientTransfer
from app.models.patient import Encounter, Patient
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
from app.services.auth import ROLE_LABELS
from app.services.patient import ENCOUNTER_STATUS_LABELS

WAITING_STATUS_LABELS: dict[WaitingListStatus, str] = {
    WaitingListStatus.WAITING: "Waiting",
    WaitingListStatus.BED_AVAILABLE: "Bed Available",
    WaitingListStatus.ALLOCATED: "Allocated",
    WaitingListStatus.CANCELLED: "Cancelled",
}

PRIORITY_ORDER: dict[PriorityLevel, int] = {
    PriorityLevel.P1: 1,
    PriorityLevel.P2: 2,
    PriorityLevel.P3: 3,
    PriorityLevel.P4: 4,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _record_bed_audit(
    db: Session,
    actor: User,
    summary: str,
    tone: ActivityTone = ActivityTone.INFO,
) -> None:
    db.add(
        OperationalActivity(
            category="Bed",
            summary=summary,
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=tone,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )


def _record_allocation_history(
    db: Session,
    *,
    action: str,
    actor: User,
    encounter: Encounter | None = None,
    patient: Patient | None = None,
    previous_bed: Bed | None = None,
    new_bed: Bed | None = None,
    allocated_at: datetime | None = None,
    ended_at: datetime | None = None,
    notes: str | None = None,
) -> None:
    db.add(
        BedAllocationHistory(
            encounter_id=encounter.id if encounter else None,
            patient_id=patient.id if patient else None,
            patient_code=patient.patient_code if patient else None,
            patient_name=patient.full_name if patient else None,
            action=action,
            previous_bed_id=previous_bed.id if previous_bed else None,
            previous_bed_code=previous_bed.bed_code if previous_bed else None,
            new_bed_id=new_bed.id if new_bed else None,
            new_bed_code=new_bed.bed_code if new_bed else None,
            staff_user_id=actor.id,
            staff_name=actor.full_name,
            allocated_at=allocated_at,
            ended_at=ended_at,
            notes=notes,
        )
    )


def _sync_department_counts(db: Session, department_name: str) -> None:
    dept = db.execute(
        select(Department).where(
            func.lower(Department.name) == department_name.strip().lower()
        )
    ).scalar_one_or_none()
    if dept is None:
        return

    beds = (
        db.execute(
            select(Bed).where(
                func.lower(Bed.department) == department_name.strip().lower()
            )
        )
        .scalars()
        .all()
    )
    if beds:
        dept.total_beds = len(beds)
        dept.occupied_beds = sum(1 for b in beds if b.status == BedStatus.OCCUPIED)


def expire_stale_holds(db: Session, *, commit: bool = False) -> int:
    """Expire any active holds whose TTL has elapsed and free their beds."""
    now = _utcnow()
    # Fast read-only probe avoids FOR UPDATE lock contention when no holds are overdue.
    has_stale = db.execute(
        select(BedHold.id)
        .where(
            BedHold.status == BedHoldStatus.ACTIVE,
            BedHold.expires_at <= now,
        )
        .limit(1)
    ).first()
    if has_stale is None:
        return 0

    stale_holds = (
        db.execute(
            select(BedHold)
            .where(
                BedHold.status == BedHoldStatus.ACTIVE,
                BedHold.expires_at <= now,
            )
            .with_for_update()
        )
        .scalars()
        .all()
    )
    if not stale_holds:
        return 0

    for hold in stale_holds:
        hold.status = BedHoldStatus.EXPIRED
        hold.released_at = now

        bed = db.execute(
            select(Bed).where(Bed.id == hold.bed_id).with_for_update()
        ).scalar_one_or_none()
        if (
            bed
            and bed.status == BedStatus.HELD
            and bed.current_encounter_id == hold.encounter_id
        ):
            bed.status = BedStatus.AVAILABLE
            bed.current_encounter_id = None

        encounter = db.execute(
            select(Encounter).where(Encounter.id == hold.encounter_id).with_for_update()
        ).scalar_one_or_none()
        if encounter and encounter.bed_allocation_status == BedAllocationStatus.HELD:
            encounter.bed_allocation_status = BedAllocationStatus.AWAITING_BED

        db.add(
            OperationalActivity(
                category="Bed",
                summary=f"Expired temporary hold on bed {bed.bed_code if bed else hold.bed_id}; bed returned to Available.",
                actor_role="System",
                tone=ActivityTone.WARNING,
                is_synthetic_seed=False,
            )
        )

    if commit:
        db.commit()
    else:
        db.flush()
    return len(stale_holds)


def _bed_to_response(
    bed: Bed,
    *,
    active_hold: BedHold | None = None,
    encounter: Encounter | None = None,
) -> BedItemResponse:
    patient = encounter.patient if encounter else None
    return BedItemResponse(
        id=bed.id,
        bed_code=bed.bed_code,
        department=bed.department,
        bed_category=bed.bed_category,
        bed_type=bed.bed_type,
        floor_or_ward=bed.floor_or_ward,
        status=bed.status,
        current_encounter_id=bed.current_encounter_id,
        current_encounter_code=encounter.encounter_code if encounter else None,
        current_patient_code=patient.patient_code if patient else None,
        current_patient_name=patient.full_name if patient else None,
        active_hold_id=active_hold.id if active_hold else None,
        hold_expires_at=_as_utc(active_hold.expires_at) if active_hold else None,
        is_synthetic=bed.is_synthetic_seed,
    )


def _hold_to_response(hold: BedHold, bed: Bed) -> BedHoldResponse:
    return BedHoldResponse(
        id=hold.id,
        bed_id=hold.bed_id,
        bed_code=bed.bed_code,
        department=bed.department,
        encounter_id=hold.encounter_id,
        status=hold.status,
        expires_at=_as_utc(hold.expires_at),
        confirmed_at=_as_utc(hold.confirmed_at) if hold.confirmed_at else None,
        released_at=_as_utc(hold.released_at) if hold.released_at else None,
    )


def _waiting_entry_to_response(
    entry: BedWaitingListEntry,
    encounter: Encounter,
    patient: Patient,
    now: datetime,
    queue_position: int | None = None,
) -> WaitingListEntryResponse:
    created = _as_utc(entry.created_at)
    wait_minutes = max(0, int((now - created).total_seconds())) // 60
    return WaitingListEntryResponse(
        id=entry.id,
        encounter_id=entry.encounter_id,
        encounter_code=encounter.encounter_code,
        patient_id=entry.patient_id,
        patient_code=patient.patient_code,
        patient_name=patient.full_name,
        required_department=entry.required_department,
        required_bed_type=entry.required_bed_type,
        clinical_priority=entry.clinical_priority,
        waiting_minutes=wait_minutes,
        queue_position=queue_position,
        status=entry.status,
        status_label=WAITING_STATUS_LABELS.get(entry.status, entry.status.value),
        created_at=created,
    )


def _find_eligible_waiting_patients(
    db: Session,
    department_name: str,
    *,
    mark_bed_available: bool = False,
) -> list[WaitingListEntryResponse]:
    """Find WAITING/BED_AVAILABLE patients matching a department, sorted by clinical priority."""
    entries = (
        db.execute(
            select(BedWaitingListEntry).where(
                func.lower(BedWaitingListEntry.required_department)
                == department_name.strip().lower(),
                BedWaitingListEntry.status.in_(
                    (WaitingListStatus.WAITING, WaitingListStatus.BED_AVAILABLE)
                ),
            )
        )
        .scalars()
        .all()
    )
    if not entries:
        return []

    sorted_entries = sorted(
        entries,
        key=lambda e: (PRIORITY_ORDER.get(e.clinical_priority, 99), _as_utc(e.created_at)),
    )
    enc_ids = [e.encounter_id for e in sorted_entries]
    encounters = (
        db.execute(
            select(Encounter)
            .options(joinedload(Encounter.patient))
            .where(Encounter.id.in_(enc_ids))
        )
        .scalars()
        .unique()
        .all()
    )
    enc_map = {e.id: e for e in encounters}
    now = _utcnow()
    responses: list[WaitingListEntryResponse] = []
    for idx, entry in enumerate(sorted_entries, start=1):
        if mark_bed_available and entry.status == WaitingListStatus.WAITING:
            entry.status = WaitingListStatus.BED_AVAILABLE
        enc = enc_map.get(entry.encounter_id)
        if enc and enc.patient:
            responses.append(
                _waiting_entry_to_response(entry, enc, enc.patient, now, queue_position=idx)
            )
    return responses


def _upsert_waiting_entry(
    db: Session,
    encounter: Encounter,
    actor: User,
) -> BedWaitingListEntry:
    existing = db.execute(
        select(BedWaitingListEntry).where(
            BedWaitingListEntry.encounter_id == encounter.id
        )
    ).scalar_one_or_none()
    req_type = encounter.required_bed_category or "Standard"

    if existing is not None:
        existing.required_department = encounter.department
        existing.required_bed_type = req_type
        existing.clinical_priority = encounter.triage_priority
        if existing.status != WaitingListStatus.BED_AVAILABLE:
            existing.status = WaitingListStatus.WAITING
        return existing

    entry = BedWaitingListEntry(
        encounter_id=encounter.id,
        patient_id=encounter.patient_id,
        required_department=encounter.department,
        required_bed_type=req_type,
        clinical_priority=encounter.triage_priority,
        status=WaitingListStatus.WAITING,
    )
    db.add(entry)
    db.flush()

    patient = db.execute(select(Patient).where(Patient.id == encounter.patient_id)).scalar_one()
    _record_allocation_history(
        db,
        action="waiting_added",
        actor=actor,
        encounter=encounter,
        patient=patient,
        notes=f"Added to waiting list for {encounter.department} ({encounter.triage_priority.value}).",
    )
    return entry


# Departments CRUD & Occupancy


def list_departments_with_occupancy(
    db: Session,
) -> list[DepartmentOccupancyDetailResponse]:
    """Compute live department-wise bed counts strictly from PostgreSQL `beds`."""
    expire_stale_holds(db, commit=True)
    departments = db.execute(select(Department).order_by(Department.name)).scalars().all()
    beds = db.execute(select(Bed)).scalars().all()
    staff_users = db.execute(select(User)).scalars().all()

    beds_by_dept: dict[str, list[Bed]] = {}
    for bed in beds:
        key = bed.department.strip().lower()
        beds_by_dept.setdefault(key, []).append(bed)

    staff_by_dept: dict[str, list[User]] = {}
    for u in staff_users:
        if u.department:
            staff_by_dept.setdefault(u.department.strip().lower(), []).append(u)

    results: list[DepartmentOccupancyDetailResponse] = []
    for dept in departments:
        dkey = dept.name.strip().lower()
        dept_beds = beds_by_dept.get(dkey, [])
        dept_staff = staff_by_dept.get(dkey, [])
        total = len(dept_beds)
        available = sum(1 for b in dept_beds if b.status == BedStatus.AVAILABLE)
        occupied = sum(1 for b in dept_beds if b.status == BedStatus.OCCUPIED)
        reserved = sum(1 for b in dept_beds if b.status == BedStatus.HELD)
        maintenance = sum(1 for b in dept_beds if b.status == BedStatus.MAINTENANCE)
        pct = round((occupied / total) * 100, 1) if total > 0 else 0.0
        on_duty_count = sum(
            1
            for u in dept_staff
            if u.is_active
            and u.availability_status.value in ("on_duty", "available")
        )
        results.append(
            DepartmentOccupancyDetailResponse(
                id=dept.id,
                code=dept.code,
                name=dept.name,
                is_active=bool(dept.is_active),
                total_beds=total,
                available_beds=available,
                occupied_beds=occupied,
                reserved_beds=reserved,
                maintenance_beds=maintenance,
                occupancy_percentage=pct,
                staff_count=len(dept_staff),
                on_duty_staff_count=on_duty_count,
            )
        )
    return results


def create_department(
    db: Session, payload: DepartmentCreateRequest, actor: User
) -> DepartmentOccupancyDetailResponse:
    try:
        dept = Department(
            code=payload.code.upper(),
            name=payload.name,
            total_beds=0,
            occupied_beds=0,
            is_synthetic_seed=False,
        )
        db.add(dept)
        db.flush()
        _record_bed_audit(
            db, actor, f"Created department {dept.name} ({dept.code}).", ActivityTone.INFO
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A department with that name or code already exists.",
        ) from exc
    db.refresh(dept)
    return DepartmentOccupancyDetailResponse(
        id=dept.id,
        code=dept.code,
        name=dept.name,
        total_beds=0,
        available_beds=0,
        occupied_beds=0,
        reserved_beds=0,
        maintenance_beds=0,
        occupancy_percentage=0.0,
    )


def update_department(
    db: Session, dept_id: uuid.UUID, payload: DepartmentUpdateRequest, actor: User
) -> DepartmentOccupancyDetailResponse:
    dept = db.execute(select(Department).where(Department.id == dept_id)).scalar_one_or_none()
    if dept is None:
        raise HTTPException(status_code=404, detail="Department not found.")
    old_name = dept.name
    try:
        if payload.code is not None:
            dept.code = payload.code.strip().upper()
        if payload.name is not None:
            dept.name = payload.name.strip()
        if payload.is_active is not None:
            dept.is_active = payload.is_active
        # Keep linked beds' denormalized department name aligned.
        if payload.name is not None and dept.name != old_name:
            linked_beds = (
                db.execute(
                    select(Bed).where(
                        or_(Bed.department_id == dept.id, func.lower(Bed.department) == old_name.lower())
                    )
                )
                .scalars()
                .all()
            )
            for b in linked_beds:
                b.department = dept.name
                b.department_id = dept.id
        _record_bed_audit(db, actor, f"Updated department {dept.name} ({dept.code}).")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Another department already uses that code or name.",
        ) from exc

    for item in list_departments_with_occupancy(db):
        if item.id == dept.id:
            return item
    raise HTTPException(status_code=404, detail="Department not found.")


# Physical Bed Inventory & Summary


def get_bed_summary(db: Session) -> BedSummaryResponse:
    expire_stale_holds(db, commit=True)
    beds = db.execute(select(Bed)).scalars().all()
    waiting = (
        db.execute(
            select(BedWaitingListEntry).where(
                BedWaitingListEntry.status.in_(
                    (WaitingListStatus.WAITING, WaitingListStatus.BED_AVAILABLE)
                )
            )
        )
        .scalars()
        .all()
    )
    return BedSummaryResponse(
        total_beds=len(beds),
        available_beds=sum(1 for b in beds if b.status == BedStatus.AVAILABLE),
        occupied_beds=sum(1 for b in beds if b.status == BedStatus.OCCUPIED),
        reserved_beds=sum(1 for b in beds if b.status == BedStatus.HELD),
        maintenance_beds=sum(1 for b in beds if b.status == BedStatus.MAINTENANCE),
        waiting_count=len(waiting),
        bed_available_alerts=sum(
            1 for w in waiting if w.status == WaitingListStatus.BED_AVAILABLE
        ),
    )


def create_bed(db: Session, payload: BedCreateRequest, actor: User) -> BedItemResponse:
    """Create a real physical bed record in PostgreSQL."""
    matched_dept = db.execute(
        select(Department).where(
            or_(
                func.lower(Department.name) == payload.department.lower(),
                func.lower(Department.code) == payload.department.lower(),
            )
        )
    ).scalar_one_or_none()

    try:
        bed = Bed(
            bed_code=payload.bed_code.upper(),
            department=matched_dept.name if matched_dept else payload.department,
            department_id=matched_dept.id if matched_dept else None,
            bed_category=payload.bed_category,
            bed_type=payload.bed_type,
            floor_or_ward=payload.floor_or_ward,
            status=BedStatus.AVAILABLE,
            is_synthetic_seed=False,
        )
        db.add(bed)
        db.flush()
        _sync_department_counts(db, bed.department)
        _find_eligible_waiting_patients(db, bed.department, mark_bed_available=True)
        _record_bed_audit(
            db,
            actor,
            f"Added physical bed {bed.bed_code} ({bed.bed_category} / {bed.bed_type}) in {bed.department}.",
            ActivityTone.INFO,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A bed with code '{payload.bed_code.upper()}' already exists.",
        ) from exc

    db.refresh(bed)
    return _bed_to_response(bed)


def update_bed_status(
    db: Session, bed_id: uuid.UUID, payload: BedStatusUpdateRequest, actor: User
) -> BedItemResponse:
    """Toggle bed between Available and Under Maintenance (never overrides occupied/reserved)."""
    bed = db.execute(select(Bed).where(Bed.id == bed_id).with_for_update()).scalar_one_or_none()
    if bed is None:
        raise HTTPException(status_code=404, detail="Bed not found.")
    if payload.status not in (BedStatus.AVAILABLE, BedStatus.MAINTENANCE):
        raise HTTPException(
            status_code=400,
            detail="Only Available or Maintenance status can be set manually.",
        )
    if bed.status in (BedStatus.OCCUPIED, BedStatus.HELD):
        raise HTTPException(
            status_code=409,
            detail="Release or discharge the current patient/hold before changing bed status.",
        )
    bed.status = payload.status
    if payload.status == BedStatus.AVAILABLE:
        _find_eligible_waiting_patients(db, bed.department, mark_bed_available=True)
    _sync_department_counts(db, bed.department)
    _record_bed_audit(
        db, actor, f"Bed {bed.bed_code} marked as {payload.status.value}.", ActivityTone.INFO
    )
    db.commit()
    db.refresh(bed)
    return _bed_to_response(bed)


def seed_sample_beds_if_empty(db: Session, actor: User) -> dict[str, int]:
    """Dev/testing helper: insert sample departments and beds ONLY if beds table is empty."""
    existing_beds = db.execute(select(Bed.id).limit(1)).first()
    if existing_beds is not None:
        return {"departments_added": 0, "beds_added": 0}

    dept_specs = [
        ("ED", "Emergency Department (ED)"),
        ("ICU", "Intensive Care Unit (ICU)"),
        ("GEN", "General Ward"),
        ("CCU", "Cardiac Care Unit (CCU)"),
    ]
    dept_map: dict[str, Department] = {}
    depts_added = 0
    for code, name in dept_specs:
        existing = db.execute(
            select(Department).where(or_(Department.code == code, func.lower(Department.name) == name.lower()))
        ).scalar_one_or_none()
        if existing is None:
            existing = Department(
                code=code, name=name, total_beds=0, occupied_beds=0, is_synthetic_seed=True
            )
            db.add(existing)
            db.flush()
            depts_added += 1
        dept_map[code] = existing

    bed_specs = [
        ("ED-101", "ED", "Emergency", "Resuscitation", "Ground Floor - Wing A"),
        ("ED-102", "ED", "Emergency", "Acute Bay", "Ground Floor - Wing A"),
        ("ICU-201", "ICU", "Critical Care", "Ventilator ICU", "Floor 2 - Critical Wing"),
        ("ICU-202", "ICU", "Critical Care", "ICU Isolation", "Floor 2 - Critical Wing"),
        ("GEN-301", "GEN", "Standard", "General Acute", "Floor 3 - East"),
        ("GEN-302", "GEN", "Standard", "General Acute", "Floor 3 - East"),
        ("CCU-401", "CCU", "Cardiac", "Cardiac Telemetry", "Floor 4 - Heart Center"),
    ]
    beds_added = 0
    for code, dkey, cat, btype, floor in bed_specs:
        dept = dept_map[dkey]
        db.add(
            Bed(
                bed_code=code,
                department=dept.name,
                department_id=dept.id,
                bed_category=cat,
                bed_type=btype,
                floor_or_ward=floor,
                status=BedStatus.AVAILABLE,
                is_synthetic_seed=True,
            )
        )
        beds_added += 1

    for dept in dept_map.values():
        _sync_department_counts(db, dept.name)

    _record_bed_audit(
        db,
        actor,
        f"Inserted {beds_added} sample development beds across {depts_added} new department(s).",
        ActivityTone.INFO,
    )
    db.commit()
    return {"departments_added": depts_added, "beds_added": beds_added}


def list_beds(
    db: Session,
    *,
    department: str | None = None,
    bed_status: BedStatus | None = None,
) -> list[BedItemResponse]:
    """List physical beds with current patient name/code and active hold metadata."""
    expire_stale_holds(db, commit=True)

    stmt = select(Bed)
    if department and department.strip():
        stmt = stmt.where(func.lower(Bed.department) == department.strip().lower())
    if bed_status is not None:
        stmt = stmt.where(Bed.status == bed_status)
    stmt = stmt.order_by(Bed.department, Bed.bed_code)
    beds = db.execute(stmt).scalars().all()

    active_holds = (
        db.execute(select(BedHold).where(BedHold.status == BedHoldStatus.ACTIVE))
        .scalars()
        .all()
    )
    hold_by_bed = {h.bed_id: h for h in active_holds}

    enc_ids = {b.current_encounter_id for b in beds if b.current_encounter_id}
    enc_map: dict[uuid.UUID, Encounter] = {}
    if enc_ids:
        encs = (
            db.execute(
                select(Encounter)
                .options(joinedload(Encounter.patient))
                .where(Encounter.id.in_(enc_ids))
            )
            .scalars()
            .unique()
            .all()
        )
        enc_map = {e.id: e for e in encs}

    return [
        _bed_to_response(
            bed,
            active_hold=hold_by_bed.get(bed.id),
            encounter=enc_map.get(bed.current_encounter_id)
            if bed.current_encounter_id
            else None,
        )
        for bed in beds
    ]


# Allocation, Waiting List, Discharge & Transfer


def mark_bed_not_required(
    db: Session, encounter_id: uuid.UUID, actor: User
) -> BedDecisionResponse:
    """Record that an encounter does not require a hospital bed."""
    expire_stale_holds(db, commit=False)
    encounter = db.execute(
        select(Encounter).where(Encounter.id == encounter_id).with_for_update()
    ).scalar_one_or_none()
    if encounter is None:
        raise HTTPException(status_code=404, detail="Encounter not found.")

    if encounter.bed_allocation_status == BedAllocationStatus.ASSIGNED:
        raise HTTPException(
            status_code=409,
            detail="A bed is already confirmed for this encounter. Release or discharge it first.",
        )

    now = _utcnow()
    active_hold = db.execute(
        select(BedHold)
        .where(
            BedHold.encounter_id == encounter.id,
            BedHold.status == BedHoldStatus.ACTIVE,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if active_hold:
        active_hold.status = BedHoldStatus.RELEASED
        active_hold.released_at = now
        bed = db.execute(
            select(Bed).where(Bed.id == active_hold.bed_id).with_for_update()
        ).scalar_one_or_none()
        if bed and bed.current_encounter_id == encounter.id:
            bed.status = BedStatus.AVAILABLE
            bed.current_encounter_id = None

    waiting_entry = db.execute(
        select(BedWaitingListEntry).where(
            BedWaitingListEntry.encounter_id == encounter.id
        )
    ).scalar_one_or_none()
    if waiting_entry and waiting_entry.status in (
        WaitingListStatus.WAITING,
        WaitingListStatus.BED_AVAILABLE,
    ):
        waiting_entry.status = WaitingListStatus.CANCELLED

    encounter.bed_requirement = BedRequirement.NOT_REQUIRED
    encounter.bed_allocation_status = BedAllocationStatus.NOT_REQUIRED
    if encounter.status == CaseStatus.AWAITING_BED:
        encounter.status = CaseStatus.TRIAGED

    _record_bed_audit(
        db,
        actor,
        f"Encounter {encounter.encounter_code} marked as No Bed Required.",
        ActivityTone.INFO,
    )
    db.commit()
    db.refresh(encounter)

    return BedDecisionResponse(
        encounter_id=encounter.id,
        encounter_code=encounter.encounter_code,
        department=encounter.department,
        bed_requirement=encounter.bed_requirement,
        bed_allocation_status=encounter.bed_allocation_status,
        encounter_status=ENCOUNTER_STATUS_LABELS.get(
            encounter.status, encounter.status.value
        ),
        message="Patient saved in queue without bed allocation (Bed Requirement: Not Required).",
    )


def request_bed_availability(
    db: Session, encounter_id: uuid.UUID, actor: User
) -> BedDecisionResponse:
    """Check compatible available beds; auto-add to Waiting List if none exist."""
    expire_stale_holds(db, commit=False)
    encounter = db.execute(
        select(Encounter).where(Encounter.id == encounter_id).with_for_update()
    ).scalar_one_or_none()
    if encounter is None:
        raise HTTPException(status_code=404, detail="Encounter not found.")

    encounter.bed_requirement = BedRequirement.REQUIRED

    if encounter.assigned_bed_id:
        assigned = db.execute(
            select(Bed).where(Bed.id == encounter.assigned_bed_id)
        ).scalar_one_or_none()
        db.commit()
        return BedDecisionResponse(
            encounter_id=encounter.id,
            encounter_code=encounter.encounter_code,
            department=encounter.department,
            bed_requirement=encounter.bed_requirement,
            bed_allocation_status=encounter.bed_allocation_status,
            encounter_status=ENCOUNTER_STATUS_LABELS.get(
                encounter.status, encounter.status.value
            ),
            assigned_bed=_bed_to_response(assigned) if assigned else None,
            message=f"Bed {assigned.bed_code} is already assigned." if assigned else "Bed already assigned.",
        )

    active_hold = db.execute(
        select(BedHold).where(
            BedHold.encounter_id == encounter.id,
            BedHold.status == BedHoldStatus.ACTIVE,
        )
    ).scalar_one_or_none()
    if active_hold:
        held_bed = db.execute(select(Bed).where(Bed.id == active_hold.bed_id)).scalar_one()
        db.commit()
        return BedDecisionResponse(
            encounter_id=encounter.id,
            encounter_code=encounter.encounter_code,
            department=encounter.department,
            bed_requirement=encounter.bed_requirement,
            bed_allocation_status=encounter.bed_allocation_status,
            encounter_status=ENCOUNTER_STATUS_LABELS.get(
                encounter.status, encounter.status.value
            ),
            active_hold=_hold_to_response(active_hold, held_bed),
            message=f"Temporary hold is active on bed {held_bed.bed_code}. Confirm to occupy.",
        )

    bed_stmt = select(Bed).where(
        func.lower(Bed.department) == encounter.department.strip().lower(),
        Bed.status == BedStatus.AVAILABLE,
    )
    if encounter.required_bed_category:
        bed_stmt = bed_stmt.where(
            func.lower(Bed.bed_category)
            == encounter.required_bed_category.strip().lower()
        )
    available_beds = db.execute(bed_stmt.order_by(Bed.bed_code)).scalars().all()

    encounter.bed_allocation_status = BedAllocationStatus.AWAITING_BED
    encounter.status = CaseStatus.AWAITING_BED

    if not available_beds:
        wait_entry = _upsert_waiting_entry(db, encounter, actor)
        patient = db.execute(select(Patient).where(Patient.id == encounter.patient_id)).scalar_one()
        db.commit()
        db.refresh(wait_entry)
        return BedDecisionResponse(
            encounter_id=encounter.id,
            encounter_code=encounter.encounter_code,
            department=encounter.department,
            bed_requirement=encounter.bed_requirement,
            bed_allocation_status=encounter.bed_allocation_status,
            encounter_status=ENCOUNTER_STATUS_LABELS.get(
                encounter.status, encounter.status.value
            ),
            available_beds=[],
            waiting_list_entry=_waiting_entry_to_response(
                wait_entry, encounter, patient, _utcnow()
            ),
            message=(
                f"No compatible beds are currently available in {encounter.department}. "
                "Patient has been added to the Bed Waiting List with status Waiting."
            ),
        )

    db.commit()
    return BedDecisionResponse(
        encounter_id=encounter.id,
        encounter_code=encounter.encounter_code,
        department=encounter.department,
        bed_requirement=encounter.bed_requirement,
        bed_allocation_status=encounter.bed_allocation_status,
        encounter_status=ENCOUNTER_STATUS_LABELS.get(
            encounter.status, encounter.status.value
        ),
        available_beds=[_bed_to_response(b) for b in available_beds],
        message=f"Found {len(available_beds)} available bed(s) in {encounter.department}. Select a bed to place a temporary hold.",
    )


def place_bed_hold(
    db: Session,
    encounter_id: uuid.UUID,
    payload: BedHoldCreateRequest,
    actor: User,
) -> BedHoldResponse:
    """Atomically place a temporary hold on an available compatible bed."""
    try:
        expire_stale_holds(db, commit=False)

        encounter = db.execute(
            select(Encounter).where(Encounter.id == encounter_id).with_for_update()
        ).scalar_one_or_none()
        if encounter is None:
            raise HTTPException(status_code=404, detail="Encounter not found.")

        if encounter.bed_allocation_status == BedAllocationStatus.ASSIGNED:
            raise HTTPException(
                status_code=409,
                detail="This encounter already has a confirmed bed assignment.",
            )

        existing_enc_hold = db.execute(
            select(BedHold).where(
                BedHold.encounter_id == encounter.id,
                BedHold.status == BedHoldStatus.ACTIVE,
            )
        ).scalar_one_or_none()
        if existing_enc_hold is not None:
            raise HTTPException(
                status_code=409,
                detail="This encounter already has an active bed hold. Confirm or release it first.",
            )

        bed = db.execute(
            select(Bed).where(Bed.id == payload.bed_id).with_for_update()
        ).scalar_one_or_none()
        if bed is None:
            raise HTTPException(status_code=404, detail="Selected bed not found.")

        if bed.department.strip().lower() != encounter.department.strip().lower():
            raise HTTPException(
                status_code=409,
                detail=f"Bed {bed.bed_code} belongs to {bed.department}, not {encounter.department}.",
            )

        if bed.status != BedStatus.AVAILABLE or bed.current_encounter_id is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Bed {bed.bed_code} is no longer available (current status: {bed.status.value}).",
            )

        now = _utcnow()
        hold = BedHold(
            bed_id=bed.id,
            encounter_id=encounter.id,
            held_by_user_id=actor.id,
            status=BedHoldStatus.ACTIVE,
            expires_at=now + timedelta(minutes=payload.hold_minutes),
        )
        bed.status = BedStatus.HELD
        bed.current_encounter_id = encounter.id
        encounter.bed_requirement = BedRequirement.REQUIRED
        encounter.bed_allocation_status = BedAllocationStatus.HELD
        encounter.status = CaseStatus.AWAITING_BED

        db.add(hold)
        patient = db.execute(select(Patient).where(Patient.id == encounter.patient_id)).scalar_one()
        _record_allocation_history(
            db,
            action="reserved",
            actor=actor,
            encounter=encounter,
            patient=patient,
            new_bed=bed,
            allocated_at=now,
            notes=f"Temporary hold ({payload.hold_minutes} min).",
        )
        _record_bed_audit(
            db,
            actor,
            f"Temporary hold placed on bed {bed.bed_code} for {encounter.encounter_code} ({payload.hold_minutes} min).",
            ActivityTone.WARNING,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Concurrent bed allocation conflict. Please retry availability check.",
        ) from exc

    db.refresh(hold)
    return _hold_to_response(hold, bed)


def confirm_bed_hold(
    db: Session,
    hold_id: uuid.UUID,
    actor: User,
) -> BedHoldResponse:
    """Confirm an active temporary hold and mark the bed Occupied."""
    now = _utcnow()
    hold = db.execute(
        select(BedHold).where(BedHold.id == hold_id).with_for_update()
    ).scalar_one_or_none()
    if hold is None:
        raise HTTPException(status_code=404, detail="Bed hold not found.")

    bed = db.execute(
        select(Bed).where(Bed.id == hold.bed_id).with_for_update()
    ).scalar_one()
    encounter = db.execute(
        select(Encounter).where(Encounter.id == hold.encounter_id).with_for_update()
    ).scalar_one()

    if hold.status != BedHoldStatus.ACTIVE:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot confirm hold because its status is '{hold.status.value}'.",
        )

    if _as_utc(hold.expires_at) <= now:
        hold.status = BedHoldStatus.EXPIRED
        hold.released_at = now
        if bed.status == BedStatus.HELD and bed.current_encounter_id == encounter.id:
            bed.status = BedStatus.AVAILABLE
            bed.current_encounter_id = None
        encounter.bed_allocation_status = BedAllocationStatus.AWAITING_BED
        _record_bed_audit(
            db,
            actor,
            f"Hold on bed {bed.bed_code} expired before confirmation for {encounter.encounter_code}.",
            ActivityTone.WARNING,
        )
        db.commit()
        raise HTTPException(
            status_code=409,
            detail="Temporary bed hold has expired. Please retry availability check.",
        )

    if bed.status != BedStatus.HELD or bed.current_encounter_id != encounter.id:
        raise HTTPException(
            status_code=409,
            detail="Bed state conflict prevents confirmation. Please check availability.",
        )

    hold.status = BedHoldStatus.CONFIRMED
    hold.confirmed_at = now
    bed.status = BedStatus.OCCUPIED
    encounter.bed_allocation_status = BedAllocationStatus.ASSIGNED
    encounter.assigned_bed_id = bed.id
    encounter.status = CaseStatus.IN_TREATMENT

    wait_entry = db.execute(
        select(BedWaitingListEntry).where(
            BedWaitingListEntry.encounter_id == encounter.id
        )
    ).scalar_one_or_none()
    if wait_entry:
        wait_entry.status = WaitingListStatus.ALLOCATED

    patient = db.execute(select(Patient).where(Patient.id == encounter.patient_id)).scalar_one()
    _record_allocation_history(
        db,
        action="allocated",
        actor=actor,
        encounter=encounter,
        patient=patient,
        new_bed=bed,
        allocated_at=now,
        notes="Confirmed assignment from temporary hold.",
    )
    _sync_department_counts(db, bed.department)
    _record_bed_audit(
        db,
        actor,
        f"Confirmed bed {bed.bed_code} assignment for {encounter.encounter_code}. Bed marked Occupied.",
        ActivityTone.SUCCESS,
    )
    db.commit()
    db.refresh(hold)
    return _hold_to_response(hold, bed)


def release_bed(
    db: Session,
    bed_id: uuid.UUID,
    actor: User,
) -> BedItemResponse:
    """Release an active hold or occupied bed cleanly inside a transaction."""
    now = _utcnow()
    bed = db.execute(
        select(Bed).where(Bed.id == bed_id).with_for_update()
    ).scalar_one_or_none()
    if bed is None:
        raise HTTPException(status_code=404, detail="Bed not found.")

    if bed.status == BedStatus.AVAILABLE:
        return _bed_to_response(bed)

    was_occupied = bed.status == BedStatus.OCCUPIED
    linked_encounter_id = bed.current_encounter_id

    active_holds = (
        db.execute(
            select(BedHold)
            .where(
                BedHold.bed_id == bed.id,
                BedHold.status == BedHoldStatus.ACTIVE,
            )
            .with_for_update()
        )
        .scalars()
        .all()
    )
    for hold in active_holds:
        hold.status = BedHoldStatus.RELEASED
        hold.released_at = now

    bed.status = BedStatus.AVAILABLE
    bed.current_encounter_id = None

    encounter_code = "N/A"
    if linked_encounter_id is not None:
        encounter = db.execute(
            select(Encounter)
            .where(Encounter.id == linked_encounter_id)
            .with_for_update()
        ).scalar_one_or_none()
        if encounter is not None:
            encounter_code = encounter.encounter_code
            patient = db.execute(select(Patient).where(Patient.id == encounter.patient_id)).scalar_one()
            if was_occupied:
                encounter.bed_allocation_status = BedAllocationStatus.RELEASED
                encounter.assigned_bed_id = None
            else:
                encounter.bed_allocation_status = BedAllocationStatus.AWAITING_BED
            _record_allocation_history(
                db,
                action="released",
                actor=actor,
                encounter=encounter,
                patient=patient,
                previous_bed=bed,
                ended_at=now,
                notes="Bed released and returned to Available.",
            )

    _sync_department_counts(db, bed.department)
    _find_eligible_waiting_patients(db, bed.department, mark_bed_available=True)
    action_word = "Released occupied bed" if was_occupied else "Released temporary hold on bed"
    _record_bed_audit(
        db,
        actor,
        f"{action_word} {bed.bed_code} (encounter {encounter_code}). Bed is now Available.",
        ActivityTone.INFO,
    )
    db.commit()
    db.refresh(bed)
    return _bed_to_response(bed)


def discharge_encounter(
    db: Session,
    encounter_id: uuid.UUID,
    payload: DischargeRequest,
    actor: User,
) -> DischargeResponse:
    """Discharge a patient, require cleaning confirmation, free bed & alert waiting list."""
    if not payload.cleaning_confirmed:
        raise HTTPException(
            status_code=400,
            detail="Cleaning and readiness check must be confirmed before releasing the bed.",
        )

    now = _utcnow()
    encounter = db.execute(
        select(Encounter).where(Encounter.id == encounter_id).with_for_update()
    ).scalar_one_or_none()
    if encounter is None:
        raise HTTPException(status_code=404, detail="Encounter not found.")

    patient = db.execute(select(Patient).where(Patient.id == encounter.patient_id)).scalar_one()
    released_bed: Bed | None = None
    if encounter.assigned_bed_id:
        released_bed = db.execute(
            select(Bed).where(Bed.id == encounter.assigned_bed_id).with_for_update()
        ).scalar_one_or_none()
        if released_bed:
            released_bed.status = BedStatus.AVAILABLE
            released_bed.current_encounter_id = None
            _sync_department_counts(db, released_bed.department)

    # Close any open active holds.
    active_holds = (
        db.execute(
            select(BedHold).where(
                BedHold.encounter_id == encounter.id,
                BedHold.status == BedHoldStatus.ACTIVE,
            )
        )
        .scalars()
        .all()
    )
    for h in active_holds:
        h.status = BedHoldStatus.RELEASED
        h.released_at = now

    encounter.status = CaseStatus.DISCHARGED
    encounter.bed_allocation_status = (
        BedAllocationStatus.RELEASED if released_bed else encounter.bed_allocation_status
    )
    encounter.assigned_bed_id = None

    eligible: list[WaitingListEntryResponse] = []
    if released_bed:
        eligible = _find_eligible_waiting_patients(
            db, released_bed.department, mark_bed_available=True
        )

    _record_allocation_history(
        db,
        action="discharged",
        actor=actor,
        encounter=encounter,
        patient=patient,
        previous_bed=released_bed,
        ended_at=now,
        notes=payload.notes or "Discharged after cleaning and readiness confirmation.",
    )
    _record_bed_audit(
        db,
        actor,
        f"Discharged {encounter.encounter_code}"
        + (f" and released bed {released_bed.bed_code}." if released_bed else "."),
        ActivityTone.SUCCESS,
    )
    db.commit()

    return DischargeResponse(
        encounter_id=encounter.id,
        encounter_code=encounter.encounter_code,
        released_bed_code=released_bed.bed_code if released_bed else None,
        eligible_waiting_patients=eligible,
        message=(
            f"Patient discharged. Bed {released_bed.bed_code} is now Available."
            + (
                f" {len(eligible)} eligible waiting patient(s) notified."
                if eligible
                else ""
            )
            if released_bed
            else "Patient discharged cleanly."
        ),
    )


def transfer_encounter_bed(
    db: Session,
    encounter_id: uuid.UUID,
    payload: TransferBedRequest,
    actor: User,
) -> TransferBedResponse:
    """Atomically release previous bed, occupy destination bed, and log transfer history."""
    now = _utcnow()
    expire_stale_holds(db, commit=False)

    encounter = db.execute(
        select(Encounter).where(Encounter.id == encounter_id).with_for_update()
    ).scalar_one_or_none()
    if encounter is None:
        raise HTTPException(status_code=404, detail="Encounter not found.")

    dest_bed = db.execute(
        select(Bed).where(Bed.id == payload.destination_bed_id).with_for_update()
    ).scalar_one_or_none()
    if dest_bed is None:
        raise HTTPException(status_code=404, detail="Destination bed not found.")

    if dest_bed.status != BedStatus.AVAILABLE or dest_bed.current_encounter_id is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Destination bed {dest_bed.bed_code} is not available ({dest_bed.status.value}).",
        )

    prev_bed: Bed | None = None
    prev_dept = encounter.department
    if encounter.assigned_bed_id:
        prev_bed = db.execute(
            select(Bed).where(Bed.id == encounter.assigned_bed_id).with_for_update()
        ).scalar_one_or_none()
        if prev_bed and prev_bed.id == dest_bed.id:
            raise HTTPException(
                status_code=400, detail="Patient is already assigned to that bed."
            )
        if prev_bed:
            prev_dept = prev_bed.department
            prev_bed.status = BedStatus.AVAILABLE
            prev_bed.current_encounter_id = None
            db.flush()

    dest_bed.status = BedStatus.OCCUPIED
    dest_bed.current_encounter_id = encounter.id
    encounter.department = dest_bed.department
    encounter.department_id = dest_bed.department_id
    encounter.assigned_bed_id = dest_bed.id
    encounter.bed_requirement = BedRequirement.REQUIRED
    encounter.bed_allocation_status = BedAllocationStatus.ASSIGNED
    encounter.status = CaseStatus.IN_TREATMENT

    transfer_code = f"TRF-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
    db.add(
        PatientTransfer(
            transfer_code=transfer_code,
            direction=TransferDirection.OUTGOING,
            from_unit=prev_dept,
            to_unit=dest_bed.department,
            priority=encounter.triage_priority,
            status=TransferStatus.COMPLETED,
            is_synthetic_seed=False,
        )
    )

    patient = db.execute(select(Patient).where(Patient.id == encounter.patient_id)).scalar_one()
    _record_allocation_history(
        db,
        action="transferred",
        actor=actor,
        encounter=encounter,
        patient=patient,
        previous_bed=prev_bed,
        new_bed=dest_bed,
        allocated_at=now,
        ended_at=now if prev_bed else None,
        notes=payload.notes or f"Transferred from {prev_dept} to {dest_bed.department}.",
    )

    _sync_department_counts(db, prev_dept)
    _sync_department_counts(db, dest_bed.department)

    eligible: list[WaitingListEntryResponse] = []
    if prev_bed:
        eligible = _find_eligible_waiting_patients(
            db, prev_bed.department, mark_bed_available=True
        )

    _record_bed_audit(
        db,
        actor,
        f"Transferred {encounter.encounter_code} from {prev_bed.bed_code if prev_bed else prev_dept} to {dest_bed.bed_code} ({dest_bed.department}).",
        ActivityTone.INFO,
    )
    db.commit()

    return TransferBedResponse(
        encounter_id=encounter.id,
        encounter_code=encounter.encounter_code,
        previous_bed_code=prev_bed.bed_code if prev_bed else None,
        new_bed_code=dest_bed.bed_code,
        destination_department=dest_bed.department,
        transfer_code=transfer_code,
        eligible_waiting_patients=eligible,
        message=f"Transferred {encounter.encounter_code} to bed {dest_bed.bed_code} in {dest_bed.department}.",
    )


def update_bed_details(
    db: Session,
    bed_id: uuid.UUID,
    payload: BedUpdateRequest,
    actor: User,
) -> BedItemResponse:
    """Update physical bed metadata (Admin only)."""
    bed = db.execute(select(Bed).where(Bed.id == bed_id)).scalar_one_or_none()
    if bed is None:
        raise HTTPException(status_code=404, detail="Bed not found.")
    data = payload.model_dump(exclude_unset=True)
    old_code = bed.bed_code
    if "bed_code" in data and data["bed_code"]:
        bed.bed_code = data["bed_code"].strip().upper()
    if "department" in data and data["department"]:
        dept_name = data["department"].strip()
        dept_row = db.execute(
            select(Department).where(func.lower(Department.name) == dept_name.lower())
        ).scalar_one_or_none()
        bed.department = dept_row.name if dept_row else dept_name
        bed.department_id = dept_row.id if dept_row else None
    if "bed_category" in data and data["bed_category"]:
        bed.bed_category = data["bed_category"].strip()
    if "bed_type" in data and data["bed_type"]:
        bed.bed_type = data["bed_type"].strip()
    if "floor_or_ward" in data and data["floor_or_ward"]:
        bed.floor_or_ward = data["floor_or_ward"].strip()
    try:
        _record_bed_audit(db, actor, f"Updated bed {old_code} -> {bed.bed_code} ({bed.department}).")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A bed with that code already exists.") from exc
    db.refresh(bed)
    return _bed_to_response(bed)


def delete_bed_if_safe(db: Session, bed_id: uuid.UUID, actor: User) -> None:
    """Safely remove a bed only when it is not occupied or temporarily held."""
    bed = db.execute(select(Bed).where(Bed.id == bed_id).with_for_update()).scalar_one_or_none()
    if bed is None:
        raise HTTPException(status_code=404, detail="Bed not found.")
    if bed.status in (BedStatus.OCCUPIED, BedStatus.HELD) or bed.current_encounter_id is not None:
        raise HTTPException(
            status_code=409,
            detail="Cannot remove a bed that is currently occupied or reserved.",
        )
    code = bed.bed_code
    db.delete(bed)
    _record_bed_audit(db, actor, f"Removed physical bed {code}.", ActivityTone.WARNING)
    db.commit()


def supervisor_override_bed(
    db: Session,
    bed_id: uuid.UUID,
    payload: SupervisorBedOverrideRequest,
    actor: User,
) -> SupervisorOverrideResponse:
    """Supervisor-only override with mandatory reason. NEVER overrides occupied/held beds (MED-11)."""
    expire_stale_holds(db, commit=False)
    bed = db.execute(select(Bed).where(Bed.id == bed_id).with_for_update()).scalar_one_or_none()
    if bed is None:
        raise HTTPException(status_code=404, detail="Bed not found.")

    active_hold = db.execute(
        select(BedHold).where(
            BedHold.bed_id == bed.id,
            BedHold.status == BedHoldStatus.ACTIVE,
        )
    ).scalar_one_or_none()

    if (
        bed.status in (BedStatus.OCCUPIED, BedStatus.HELD)
        or bed.current_encounter_id is not None
        or active_hold is not None
    ):
        audit = SupervisorOverrideAudit(
            supervisor_user_id=actor.id,
            target_resource_type="bed",
            target_resource_id=bed.id,
            target_resource_code=bed.bed_code,
            requested_action=payload.action,
            reason=payload.reason,
            outcome="rejected_occupied_or_held",
        )
        db.add(audit)
        _record_bed_audit(
            db,
            actor,
            f"Supervisor override REJECTED on occupied/held bed {bed.bed_code} (existing assignment preserved).",
            ActivityTone.WARNING,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Override rejected: bed {bed.bed_code} is currently occupied or held. Existing assignment preserved.",
        )

    bed.status = BedStatus.AVAILABLE if payload.action == "set_available" else BedStatus.MAINTENANCE
    audit = SupervisorOverrideAudit(
        supervisor_user_id=actor.id,
        target_resource_type="bed",
        target_resource_id=bed.id,
        target_resource_code=bed.bed_code,
        requested_action=payload.action,
        reason=payload.reason,
        outcome="applied",
    )
    db.add(audit)
    _record_bed_audit(
        db,
        actor,
        f"Supervisor override applied on bed {bed.bed_code}: {payload.action}.",
        ActivityTone.INFO,
    )
    db.commit()
    db.refresh(audit)
    return SupervisorOverrideResponse(
        override_id=audit.id,
        bed_id=bed.id,
        bed_code=bed.bed_code,
        action=payload.action,
        outcome="applied",
        reason=payload.reason,
        message=f"Override applied on bed {bed.bed_code}.",
    )


def list_waiting_list(db: Session) -> list[WaitingListEntryResponse]:
    """List waiting-list entries ordered by clinical priority P1->P4, then wait time."""
    entries = (
        db.execute(
            select(BedWaitingListEntry).where(
                BedWaitingListEntry.status.in_(
                    (
                        WaitingListStatus.WAITING,
                        WaitingListStatus.BED_AVAILABLE,
                        WaitingListStatus.ALLOCATED,
                        WaitingListStatus.CANCELLED,
                    )
                )
            )
        )
        .scalars()
        .all()
    )
    if not entries:
        return []

    enc_ids = [e.encounter_id for e in entries]
    enc_rows = (
        db.execute(
            select(Encounter)
            .options(joinedload(Encounter.patient))
            .where(Encounter.id.in_(enc_ids))
        )
        .scalars()
        .unique()
        .all()
    )
    enc_map = {e.id: e for e in enc_rows}

    active = [
        e for e in entries
        if e.status in (WaitingListStatus.WAITING, WaitingListStatus.BED_AVAILABLE)
    ]
    inactive = [e for e in entries if e not in active]
    active.sort(
        key=lambda e: (
            PRIORITY_ORDER.get(e.clinical_priority, 99),
            _as_utc(enc_map[e.encounter_id].arrived_at) if e.encounter_id in enc_map else _as_utc(e.created_at),
            enc_map[e.encounter_id].encounter_code if e.encounter_id in enc_map else "",
            str(e.encounter_id),
        )
    )
    inactive.sort(key=lambda e: _as_utc(e.updated_at), reverse=True)
    now = _utcnow()

    result: list[WaitingListEntryResponse] = []
    for pos, entry in enumerate(active, start=1):
        enc = enc_map.get(entry.encounter_id)
        if enc and enc.patient:
            result.append(
                _waiting_entry_to_response(entry, enc, enc.patient, now, queue_position=pos)
            )
    for entry in inactive:
        enc = enc_map.get(entry.encounter_id)
        if enc and enc.patient:
            result.append(
                _waiting_entry_to_response(entry, enc, enc.patient, now, queue_position=None)
            )
    return result


def cancel_waiting_entry(
    db: Session, entry_id: uuid.UUID, actor: User
) -> WaitingListEntryResponse:
    entry = db.execute(
        select(BedWaitingListEntry).where(BedWaitingListEntry.id == entry_id)
    ).scalar_one_or_none()
    if entry is None:
        raise HTTPException(status_code=404, detail="Waiting list entry not found.")
    entry.status = WaitingListStatus.CANCELLED
    _record_bed_audit(db, actor, f"Cancelled waiting list entry {entry.id}.")
    db.commit()
    enc = (
        db.execute(
            select(Encounter)
            .options(joinedload(Encounter.patient))
            .where(Encounter.id == entry.encounter_id)
        )
        .scalars()
        .unique()
        .one()
    )
    return _waiting_entry_to_response(entry, enc, enc.patient, _utcnow(), queue_position=None)


def list_allocation_history(
    db: Session, *, limit: int = 50
) -> list[BedAllocationHistoryResponse]:
    rows = (
        db.execute(
            select(BedAllocationHistory)
            .order_by(desc(BedAllocationHistory.created_at))
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return [
        BedAllocationHistoryResponse(
            id=r.id,
            encounter_id=r.encounter_id,
            patient_code=r.patient_code,
            patient_name=r.patient_name,
            action=r.action,
            previous_bed_code=r.previous_bed_code,
            new_bed_code=r.new_bed_code,
            staff_name=r.staff_name,
            allocated_at=_as_utc(r.allocated_at) if r.allocated_at else None,
            ended_at=_as_utc(r.ended_at) if r.ended_at else None,
            notes=r.notes,
            created_at=_as_utc(r.created_at),
        )
        for r in rows
    ]
