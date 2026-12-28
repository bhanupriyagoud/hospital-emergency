"""Atomic inter-department patient transfer service (MED-06 and MED-07).

Guarantees:
- MED-06: Failed destination transfer preserves the ENTIRE source assignment
  (department, occupied bed, equipment, staff, active bundle) and logs a FAILED
  transfer record with reason before returning HTTP 409 Conflict.
- MED-07: Successful transfer atomically assigns the complete destination bundle,
  updates encounter department/bed/version, releases all source reservations, and
  records COMPLETED transfer + audit history inside ONE PostgreSQL transaction.

Canonical Deadlock-Free Lock Order (single-table SELECT ... FOR UPDATE, zero outer joins):
  1. Encounter (by id)
  2. Source ResourceBundle (by id)
  3. Beds: union of source bed + destination candidates ordered by (bed_code ASC, id ASC)
  4. EquipmentDevice: union of source + destination candidates ordered by (equipment_code ASC, id ASC)
  5. User staff: union of source + destination candidates ordered by (staff_code ASC, id ASC)
"""

from datetime import datetime
import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import get_clock
from app.models.bed import Bed, BedAllocationHistory, BedHold
from app.models.enums import (
    ActivityTone,
    BedAllocationStatus,
    BedHoldStatus,
    BedRequirement,
    BedStatus,
    CaseStatus,
    EquipmentStatus,
    HospitalRole,
    ResourceHoldStatus,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
    TransferDirection,
    TransferStatus,
)
from app.models.equipment import EquipmentDevice
from app.models.operations import Department, OperationalActivity, PatientTransfer
from app.models.patient import Encounter, Patient
from app.models.resource_bundle import ResourceBundle, ResourceBundleItem
from app.models.user import User
from app.schemas.transfer import AtomicTransferRequest, TransferRecordResponse
from app.services.auth import ROLE_LABELS
from app.services.outbox import enqueue_outbox_event
from app.services.patient import assert_department_access, get_scoped_department


def _generate_transfer_code(now: datetime) -> str:
    return f"TRF-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


def _generate_bundle_code(now: datetime) -> str:
    return f"BND-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


def _sync_dept_bed_counts(db: Session, department_name: str) -> None:
    dept = db.execute(
        select(Department).where(func.lower(Department.name) == department_name.strip().lower())
    ).scalar_one_or_none()
    if dept is None:
        return
    total = int(
        db.execute(
            select(func.count(Bed.id)).where(
                func.lower(Bed.department) == department_name.strip().lower()
            )
        ).scalar_one()
    )
    occupied = int(
        db.execute(
            select(func.count(Bed.id)).where(
                func.lower(Bed.department) == department_name.strip().lower(),
                Bed.status == BedStatus.OCCUPIED,
            )
        ).scalar_one()
    )
    dept.total_beds = total
    dept.occupied_beds = occupied


def _active_reserved_ids(
    db: Session, resource_type: str, *, exclude_bundle_id: uuid.UUID | None = None
) -> set[uuid.UUID]:
    stmt = select(ResourceBundleItem.resource_id).where(
        ResourceBundleItem.resource_type == resource_type,
        ResourceBundleItem.is_active.is_(True),
    )
    if exclude_bundle_id is not None:
        stmt = stmt.where(ResourceBundleItem.bundle_id != exclude_bundle_id)
    return set(db.execute(stmt).scalars().all())


def _record_failed_transfer_audit(
    db: Session,
    *,
    now: datetime,
    actor: User,
    encounter_id: uuid.UUID,
    patient_id: uuid.UUID,
    encounter_code: str,
    priority,
    source_dept: str,
    dest_dept: str,
    source_bed_id: uuid.UUID | None,
    source_bed_code: str | None,
    source_bundle_id: uuid.UUID | None,
    reason: str,
    failure_reason: str,
    notes: str | None,
) -> PatientTransfer:
    """Persist a FAILED transfer attempt and audit entry in a clean transaction."""
    transfer_code = _generate_transfer_code(now)
    record = PatientTransfer(
        transfer_code=transfer_code,
        encounter_id=encounter_id,
        patient_id=patient_id,
        direction=TransferDirection.OUTGOING,
        from_unit=source_dept,
        to_unit=dest_dept,
        source_bed_id=source_bed_id,
        source_bed_code=source_bed_code,
        source_bundle_id=source_bundle_id,
        priority=priority,
        status=TransferStatus.FAILED,
        requested_by_user_id=actor.id,
        reason=reason,
        failure_reason=failure_reason[:400],
        notes=notes,
        is_synthetic_seed=False,
        requested_at=now,
        failed_at=now,
    )
    db.add(record)
    db.add(
        BedAllocationHistory(
            encounter_id=encounter_id,
            patient_id=patient_id,
            action="transfer_failed",
            previous_bed_code=source_bed_code,
            new_bed_code=None,
            staff_user_id=actor.id,
            staff_name=actor.full_name,
            allocated_at=now,
            notes=f"Transfer {transfer_code} to {dest_dept} failed: {failure_reason}"[:300],
        )
    )
    db.add(
        OperationalActivity(
            category="Transfer",
            summary=(
                f"Transfer {transfer_code} failed for {encounter_code} "
                f"({source_dept} -> {dest_dept}): {failure_reason}"
            )[:300],
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=ActivityTone.WARNING,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )
    enqueue_outbox_event(
        db,
        event_type="transfer.failed",
        aggregate_type="transfer",
        aggregate_id=record.id,
        department=source_dept,
        secondary_department=dest_dept,
        payload={
            "transfer_code": transfer_code,
            "encounter_code": encounter_code,
            "source_department": source_dept,
            "destination_department": dest_dept,
            "status": TransferStatus.FAILED.value,
        },
    )
    db.commit()
    db.refresh(record)
    return record


def _to_transfer_response(
    db: Session,
    tr: PatientTransfer,
    *,
    assigned_resources: list[str] | None = None,
    released_resources: list[str] | None = None,
    message: str | None = None,
) -> TransferRecordResponse:
    enc_code: str | None = None
    pat_code: str | None = None
    req_name: str | None = None
    if tr.encounter_id:
        enc_code = db.execute(
            select(Encounter.encounter_code).where(Encounter.id == tr.encounter_id)
        ).scalar_one_or_none()
    if tr.patient_id:
        pat_code = db.execute(
            select(Patient.patient_code).where(Patient.id == tr.patient_id)
        ).scalar_one_or_none()
    if tr.requested_by_user_id:
        req_name = db.execute(
            select(User.full_name).where(User.id == tr.requested_by_user_id)
        ).scalar_one_or_none()

    assigned = assigned_resources
    if assigned is None and tr.destination_bundle_id:
        assigned = list(
            db.execute(
                select(ResourceBundleItem.resource_code)
                .where(ResourceBundleItem.bundle_id == tr.destination_bundle_id)
                .order_by(ResourceBundleItem.resource_type, ResourceBundleItem.resource_code)
            )
            .scalars()
            .all()
        )
    released = released_resources
    if released is None and tr.source_bundle_id and tr.status == TransferStatus.COMPLETED:
        released = list(
            db.execute(
                select(ResourceBundleItem.resource_code)
                .where(ResourceBundleItem.bundle_id == tr.source_bundle_id)
                .order_by(ResourceBundleItem.resource_type, ResourceBundleItem.resource_code)
            )
            .scalars()
            .all()
        )

    return TransferRecordResponse(
        id=tr.id,
        transfer_code=tr.transfer_code,
        encounter_id=tr.encounter_id,
        encounter_code=enc_code,
        patient_id=tr.patient_id,
        patient_code=pat_code,
        direction=tr.direction,
        from_unit=tr.from_unit,
        to_unit=tr.to_unit,
        source_bed_id=tr.source_bed_id,
        source_bed_code=tr.source_bed_code,
        destination_bed_id=tr.destination_bed_id,
        destination_bed_code=tr.destination_bed_code,
        source_bundle_id=tr.source_bundle_id,
        destination_bundle_id=tr.destination_bundle_id,
        priority=tr.priority,
        status=tr.status,
        requested_by_user_id=tr.requested_by_user_id,
        requested_by_name=req_name,
        reason=tr.reason,
        failure_reason=tr.failure_reason,
        notes=tr.notes,
        requested_at=tr.requested_at,
        completed_at=tr.completed_at,
        failed_at=tr.failed_at,
        assigned_resources=assigned or [],
        released_resources=released or [],
        message=message,
    )


def _write_completion_audit(
    db: Session,
    *,
    transfer_code: str,
    now: datetime,
    actor: User,
    encounter: Encounter,
    source_dept: str,
    dest_dept: str,
    source_bed: Bed | None,
    dest_bed: Bed | None,
    source_bundle_id: uuid.UUID | None,
    dest_bundle_id: uuid.UUID,
    reason: str,
    notes: str | None,
) -> PatientTransfer:
    """Write COMPLETED transfer record, bed allocation history, and operational audit."""
    transfer_row = PatientTransfer(
        transfer_code=transfer_code,
        encounter_id=encounter.id,
        patient_id=encounter.patient_id,
        direction=TransferDirection.OUTGOING,
        from_unit=source_dept,
        to_unit=dest_dept,
        source_bed_id=source_bed.id if source_bed else None,
        source_bed_code=source_bed.bed_code if source_bed else None,
        destination_bed_id=dest_bed.id if dest_bed else None,
        destination_bed_code=dest_bed.bed_code if dest_bed else None,
        source_bundle_id=source_bundle_id,
        destination_bundle_id=dest_bundle_id,
        priority=encounter.triage_priority,
        status=TransferStatus.COMPLETED,
        requested_by_user_id=actor.id,
        reason=reason,
        notes=notes,
        is_synthetic_seed=False,
        requested_at=now,
        completed_at=now,
    )
    db.add(transfer_row)
    db.add(
        BedAllocationHistory(
            encounter_id=encounter.id,
            patient_id=encounter.patient_id,
            action="transfer_completed",
            previous_bed_code=source_bed.bed_code if source_bed else None,
            new_bed_code=dest_bed.bed_code if dest_bed else None,
            staff_user_id=actor.id,
            staff_name=actor.full_name,
            allocated_at=now,
            ended_at=now if source_bed else None,
            notes=f"Atomic transfer {transfer_code}: {source_dept} -> {dest_dept} ({reason})"[:300],
        )
    )
    db.add(
        OperationalActivity(
            category="Transfer",
            summary=(
                f"Completed transfer {transfer_code} for {encounter.encounter_code} "
                f"({source_dept} -> {dest_dept})."
            )[:300],
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=ActivityTone.SUCCESS,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )
    db.flush()
    enqueue_outbox_event(
        db,
        event_type="transfer.completed",
        aggregate_type="transfer",
        aggregate_id=transfer_row.id,
        department=source_dept,
        secondary_department=dest_dept,
        aggregate_version=encounter.version,
        payload={
            "transfer_code": transfer_code,
            "encounter_code": encounter.encounter_code,
            "source_department": source_dept,
            "destination_department": dest_dept,
            "source_bed_code": source_bed.bed_code if source_bed else None,
            "destination_bed_code": dest_bed.bed_code if dest_bed else None,
            "status": TransferStatus.COMPLETED.value,
        },
    )
    db.flush()
    return transfer_row


def execute_atomic_transfer(
    db: Session,
    payload: AtomicTransferRequest,
    actor: User,
) -> TransferRecordResponse:
    """Execute an all-or-nothing inter-department resource-bundle transfer (MED-06/MED-07)."""
    now = get_clock().now()
    dest_dept = payload.destination_department.strip()
    reason = payload.reason.strip()
    notes = (payload.notes or "").strip() or None

    # Pre-check encounter existence without outer joins or premature locks.
    preview_enc = db.execute(
        select(Encounter).where(Encounter.id == payload.encounter_id)
    ).scalar_one_or_none()
    if preview_enc is None:
        raise HTTPException(status_code=404, detail="Encounter not found.")
    assert_department_access(actor, preview_enc.department)

    # Snapshot metadata for clean FAILED audit logging if transaction rolls back.
    snapshot_enc_id = preview_enc.id
    snapshot_pat_id = preview_enc.patient_id
    snapshot_enc_code = preview_enc.encounter_code
    snapshot_priority = preview_enc.triage_priority
    snapshot_dept = preview_enc.department
    snapshot_bed_id = preview_enc.assigned_bed_id

    try:
        # Lock 1: Encounter (single-table SELECT ... FOR UPDATE)
        encounter = db.execute(
            select(Encounter)
            .where(Encounter.id == payload.encounter_id)
            .with_for_update()
        ).scalar_one()

        source_dept = encounter.department
        if source_dept.strip().lower() == dest_dept.lower():
            # Treat concurrent duplicate transfer (after winner already moved encounter) as 409!
            curr_bed_id = encounter.assigned_bed_id
            failure_msg = (
                f"Encounter {encounter.encounter_code} is already assigned to {source_dept}."
            )
            db.rollback()
            tr_fail = _record_failed_transfer_audit(
                db,
                now=now,
                actor=actor,
                encounter_id=snapshot_enc_id,
                patient_id=snapshot_pat_id,
                encounter_code=snapshot_enc_code,
                priority=snapshot_priority,
                source_dept=source_dept,
                dest_dept=dest_dept,
                source_bed_id=curr_bed_id,
                source_bed_code=None,
                source_bundle_id=None,
                reason=reason,
                failure_reason=failure_msg,
                notes=notes,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{failure_msg} (transfer {tr_fail.transfer_code})",
            )

        # Lock 2: Active source ResourceBundle (if any)
        source_bundle = db.execute(
            select(ResourceBundle)
            .where(
                ResourceBundle.encounter_id == encounter.id,
                ResourceBundle.status.in_((ResourceHoldStatus.CONFIRMED, ResourceHoldStatus.HELD)),
            )
            .order_by(ResourceBundle.created_at.desc(), ResourceBundle.id.asc())
            .with_for_update()
        ).scalars().first()

        source_items: list[ResourceBundleItem] = []
        if source_bundle is not None:
            source_items = list(
                db.execute(
                    select(ResourceBundleItem)
                    .where(
                        ResourceBundleItem.bundle_id == source_bundle.id,
                        ResourceBundleItem.is_active.is_(True),
                    )
                    .order_by(ResourceBundleItem.resource_type, ResourceBundleItem.resource_code)
                )
                .scalars()
                .all()
            )

        # Validate patient actually has an active source assignment.
        source_bed_id = encounter.assigned_bed_id
        if source_bed_id is None:
            for item in source_items:
                if item.resource_type == "bed":
                    source_bed_id = item.resource_id
                    break

        if source_bed_id is None and source_bundle is None:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Encounter has no active source bed or resource bundle to transfer.",
            )

        source_eq_ids = {i.resource_id for i in source_items if i.resource_type == "equipment"}
        source_staff_ids = {i.resource_id for i in source_items if i.resource_type == "staff"}

        # Determine destination requirements (explicit request overrides source bundle defaults).
        target_bed_cat = (
            payload.destination_bed_category
            if payload.destination_bed_category is not None
            else (source_bundle.required_bed_category if source_bundle else None)
        )
        if payload.destination_equipment_categories is not None:
            req_eq_cats = sorted(
                [c.strip() for c in payload.destination_equipment_categories if c and c.strip()],
                key=lambda s: s.lower(),
            )
        elif source_bundle and source_bundle.required_equipment_categories:
            req_eq_cats = sorted(
                [c.strip() for c in source_bundle.required_equipment_categories.split(",") if c.strip()],
                key=lambda s: s.lower(),
            )
        else:
            req_eq_cats = []

        if payload.destination_staff_role is not None:
            req_staff_role: HospitalRole | None = payload.destination_staff_role
        elif source_bundle and source_bundle.required_staff_role:
            req_staff_role = HospitalRole(source_bundle.required_staff_role)
        else:
            req_staff_role = None

        dest_dept_row = db.execute(
            select(Department).where(func.lower(Department.name) == dest_dept.lower())
        ).scalar_one_or_none()

        # Collect IDs to lock deterministically (prevents A->B / B->A deadlocks)
        held_bed_ids = set(
            db.execute(
                select(BedHold.bed_id).where(BedHold.status == BedHoldStatus.ACTIVE)
            ).scalars().all()
        )
        reserved_bed_ids = _active_reserved_ids(db, "bed")
        reserved_eq_ids = _active_reserved_ids(db, "equipment")
        reserved_staff_ids = _active_reserved_ids(db, "staff")

        bed_ids_to_lock: set[uuid.UUID] = set()
        if source_bed_id is not None:
            bed_ids_to_lock.add(source_bed_id)
        if payload.require_bed:
            dest_bed_q = select(Bed.id).where(
                func.lower(Bed.department) == dest_dept.lower(),
                Bed.status == BedStatus.AVAILABLE,
            )
            if target_bed_cat and target_bed_cat.strip():
                dest_bed_q = dest_bed_q.where(
                    func.lower(Bed.bed_category) == target_bed_cat.strip().lower()
                )
            bed_ids_to_lock.update(db.execute(dest_bed_q).scalars().all())

        # Lock 3: Beds sorted strictly by (bed_code ASC, id ASC)
        locked_beds: list[Bed] = []
        if bed_ids_to_lock:
            locked_beds = list(
                db.execute(
                    select(Bed)
                    .where(Bed.id.in_(bed_ids_to_lock))
                    .order_by(Bed.bed_code.asc(), Bed.id.asc())
                    .with_for_update()
                )
                .scalars()
                .all()
            )
        bed_map = {b.id: b for b in locked_beds}
        source_bed = bed_map.get(source_bed_id) if source_bed_id else None
        source_bed_code = source_bed.bed_code if source_bed else None

        # Collect & lock 4: Equipment sorted strictly by (equipment_code ASC, id ASC)
        eq_ids_to_lock: set[uuid.UUID] = set(source_eq_ids)
        if req_eq_cats:
            lower_cats = {c.lower() for c in req_eq_cats}
            dest_eq_q = select(EquipmentDevice.id).where(
                func.lower(EquipmentDevice.department) == dest_dept.lower(),
                func.lower(EquipmentDevice.category).in_(lower_cats),
                EquipmentDevice.status == EquipmentStatus.AVAILABLE,
            )
            eq_ids_to_lock.update(db.execute(dest_eq_q).scalars().all())

        locked_eq: list[EquipmentDevice] = []
        if eq_ids_to_lock:
            locked_eq = list(
                db.execute(
                    select(EquipmentDevice)
                    .where(EquipmentDevice.id.in_(eq_ids_to_lock))
                    .order_by(EquipmentDevice.equipment_code.asc(), EquipmentDevice.id.asc())
                    .with_for_update()
                )
                .scalars()
                .all()
            )
        eq_map = {e.id: e for e in locked_eq}

        # Collect & lock 5: Staff sorted strictly by (staff_code ASC, id ASC)
        staff_ids_to_lock: set[uuid.UUID] = set(source_staff_ids)
        if req_staff_role is not None:
            dest_staff_q = select(User.id).where(
                User.role == req_staff_role,
                func.lower(User.department) == dest_dept.lower(),
                User.approval_status == StaffApprovalStatus.APPROVED,
                User.is_active.is_(True),
                User.availability_status.in_(
                    (StaffAvailabilityStatus.ON_DUTY, StaffAvailabilityStatus.AVAILABLE)
                ),
            )
            staff_ids_to_lock.update(db.execute(dest_staff_q).scalars().all())

        locked_staff: list[User] = []
        if staff_ids_to_lock:
            locked_staff = list(
                db.execute(
                    select(User)
                    .where(User.id.in_(staff_ids_to_lock))
                    .order_by(User.staff_code.asc(), User.id.asc())
                    .with_for_update()
                )
                .scalars()
                .all()
            )

        # Revalidate destination bundle availability after acquiring all locks
        missing_reasons: list[str] = []
        selected_dest_bed: Bed | None = None
        selected_dest_eq: list[EquipmentDevice] = []
        selected_dest_staff: User | None = None

        if payload.require_bed:
            for cand in locked_beds:
                if (
                    cand.id != source_bed_id
                    and cand.department.strip().lower() == dest_dept.lower()
                    and cand.status == BedStatus.AVAILABLE
                    and cand.current_encounter_id is None
                    and cand.id not in reserved_bed_ids
                    and cand.id not in held_bed_ids
                    and (
                        not target_bed_cat
                        or cand.bed_category.strip().lower() == target_bed_cat.strip().lower()
                    )
                ):
                    selected_dest_bed = cand
                    break
            if selected_dest_bed is None:
                missing_reasons.append(
                    f"bed ({target_bed_cat or 'any category'}) in {dest_dept}"
                )

        if req_eq_cats:
            picked_eq_ids: set[uuid.UUID] = set()
            for cat in req_eq_cats:
                match = next(
                    (
                        d
                        for d in locked_eq
                        if d.department.strip().lower() == dest_dept.lower()
                        and d.category.strip().lower() == cat.lower()
                        and d.status == EquipmentStatus.AVAILABLE
                        and d.id not in reserved_eq_ids
                        and d.id not in source_eq_ids
                        and d.id not in picked_eq_ids
                    ),
                    None,
                )
                if match is None:
                    missing_reasons.append(f"equipment ({cat}) in {dest_dept}")
                else:
                    picked_eq_ids.add(match.id)
                    selected_dest_eq.append(match)

        if req_staff_role is not None:
            selected_dest_staff = next(
                (
                    s
                    for s in locked_staff
                    if s.role == req_staff_role
                    and (s.department or "").strip().lower() == dest_dept.lower()
                    and s.approval_status == StaffApprovalStatus.APPROVED
                    and s.is_active
                    and s.availability_status
                    in (StaffAvailabilityStatus.ON_DUTY, StaffAvailabilityStatus.AVAILABLE)
                    and s.id not in reserved_staff_ids
                    and s.id not in source_staff_ids
                ),
                None,
            )
            if selected_dest_staff is None:
                role_label = ROLE_LABELS.get(req_staff_role, req_staff_role.value)
                missing_reasons.append(f"qualified {role_label} in {dest_dept}")

        # MED-06: If any destination resource is missing, preserve source state
        if missing_reasons:
            source_bundle_id = source_bundle.id if source_bundle else None
            failure_msg = (
                f"Unavailable destination resource(s): {', '.join(missing_reasons)}. "
                "Existing source assignment preserved."
            )
            db.rollback()
            tr_fail = _record_failed_transfer_audit(
                db,
                now=now,
                actor=actor,
                encounter_id=snapshot_enc_id,
                patient_id=snapshot_pat_id,
                encounter_code=snapshot_enc_code,
                priority=snapshot_priority,
                source_dept=source_dept,
                dest_dept=dest_dept,
                source_bed_id=source_bed_id,
                source_bed_code=source_bed_code,
                source_bundle_id=source_bundle_id,
                reason=reason,
                failure_reason=failure_msg,
                notes=notes,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{failure_msg} (transfer {tr_fail.transfer_code})",
            )

        # MED-07: Atomic swap inside one transaction
        released_codes: list[str] = []
        assigned_codes: list[str] = []

        # 1. Release all active source bundle items first so partial unique indexes
        #    never conflict during same-transaction commit.
        if source_bundle is not None:
            for item in source_items:
                item.is_active = False
                item.released_at = now
                released_codes.append(item.resource_code)
                if item.resource_type == "bed":
                    b = bed_map.get(item.resource_id)
                    if b is not None:
                        b.status = BedStatus.AVAILABLE
                        b.current_encounter_id = None
                elif item.resource_type == "equipment":
                    e = eq_map.get(item.resource_id)
                    if e is not None:
                        e.status = EquipmentStatus.AVAILABLE
                # Staff reservation released immediately by is_active = False.
            source_bundle.status = ResourceHoldStatus.CANCELLED
            source_bundle.cancelled_at = now
            source_bundle.notes = (
                f"{source_bundle.notes} | Released on transfer to {dest_dept}."
                if source_bundle.notes
                else f"Released on atomic transfer to {dest_dept}."
            )[:300]

        # Also release standalone source bed if not already released via source_bundle.
        if source_bed is not None and source_bed.current_encounter_id == encounter.id:
            source_bed.status = BedStatus.AVAILABLE
            source_bed.current_encounter_id = None
            if source_bed.bed_code not in released_codes:
                released_codes.append(source_bed.bed_code)

        db.flush()

        # 2. Create confirmed destination ResourceBundle & occupy/assign every resource.
        dest_bundle = ResourceBundle(
            bundle_code=_generate_bundle_code(now),
            encounter_id=encounter.id,
            patient_id=encounter.patient_id,
            department=dest_dept,
            required_bed_category=target_bed_cat,
            required_equipment_categories=", ".join(req_eq_cats) if req_eq_cats else None,
            required_staff_role=req_staff_role.value if req_staff_role else None,
            status=ResourceHoldStatus.CONFIRMED,
            created_by_user_id=actor.id,
            created_at=now,
            expires_at=now,
            confirmed_at=now,
            notes=f"Assigned via atomic transfer from {source_dept}."[:300],
        )
        db.add(dest_bundle)
        db.flush()

        if selected_dest_bed is not None:
            selected_dest_bed.status = BedStatus.OCCUPIED
            selected_dest_bed.current_encounter_id = encounter.id
            db.add(
                ResourceBundleItem(
                    bundle_id=dest_bundle.id,
                    resource_type="bed",
                    resource_id=selected_dest_bed.id,
                    resource_code=selected_dest_bed.bed_code,
                    resource_label=f"{selected_dest_bed.department} ({selected_dest_bed.bed_category})",
                    is_active=True,
                    created_at=now,
                )
            )
            assigned_codes.append(selected_dest_bed.bed_code)

        for dev in selected_dest_eq:
            dev.status = EquipmentStatus.IN_USE
            db.add(
                ResourceBundleItem(
                    bundle_id=dest_bundle.id,
                    resource_type="equipment",
                    resource_id=dev.id,
                    resource_code=dev.equipment_code,
                    resource_label=f"{dev.name} ({dev.category})",
                    is_active=True,
                    created_at=now,
                )
            )
            assigned_codes.append(dev.equipment_code)

        if selected_dest_staff is not None:
            staff_code = selected_dest_staff.staff_code or str(selected_dest_staff.id)[:8]
            db.add(
                ResourceBundleItem(
                    bundle_id=dest_bundle.id,
                    resource_type="staff",
                    resource_id=selected_dest_staff.id,
                    resource_code=staff_code,
                    resource_label=(
                        f"{selected_dest_staff.full_name} "
                        f"({ROLE_LABELS.get(selected_dest_staff.role, selected_dest_staff.role.value)})"
                    ),
                    is_active=True,
                    created_at=now,
                )
            )
            assigned_codes.append(staff_code)

        # 3. Update Encounter assignment & increment version.
        encounter.department = dest_dept
        encounter.department_id = dest_dept_row.id if dest_dept_row else None
        encounter.assigned_bed_id = selected_dest_bed.id if selected_dest_bed else None
        if selected_dest_bed is not None:
            encounter.bed_requirement = BedRequirement.REQUIRED
            encounter.bed_allocation_status = BedAllocationStatus.ASSIGNED
            encounter.status = CaseStatus.IN_TREATMENT
        else:
            encounter.bed_allocation_status = BedAllocationStatus.NOT_REQUIRED
        encounter.version = (encounter.version or 1) + 1

        _sync_dept_bed_counts(db, source_dept)
        _sync_dept_bed_counts(db, dest_dept)

        transfer_code = _generate_transfer_code(now)
        transfer_row = _write_completion_audit(
            db,
            transfer_code=transfer_code,
            now=now,
            actor=actor,
            encounter=encounter,
            source_dept=source_dept,
            dest_dept=dest_dept,
            source_bed=source_bed,
            dest_bed=selected_dest_bed,
            source_bundle_id=source_bundle.id if source_bundle else None,
            dest_bundle_id=dest_bundle.id,
            reason=reason,
            notes=notes,
        )
        db.commit()
    except HTTPException:
        raise
    except IntegrityError as exc:
        db.rollback()
        failure_msg = "Concurrent transfer conflict detected by database uniqueness constraint."
        _record_failed_transfer_audit(
            db,
            now=now,
            actor=actor,
            encounter_id=snapshot_enc_id,
            patient_id=snapshot_pat_id,
            encounter_code=snapshot_enc_code,
            priority=snapshot_priority,
            source_dept=snapshot_dept,
            dest_dept=dest_dept,
            source_bed_id=snapshot_bed_id,
            source_bed_code=None,
            source_bundle_id=None,
            reason=reason,
            failure_reason=failure_msg,
            notes=notes,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=failure_msg,
        ) from exc
    except Exception:
        db.rollback()
        raise

    db.refresh(transfer_row)
    return _to_transfer_response(
        db,
        transfer_row,
        assigned_resources=assigned_codes,
        released_resources=released_codes,
        message=(
            f"Transferred {transfer_row.transfer_code} atomically from "
            f"{transfer_row.from_unit} to {transfer_row.to_unit}."
        ),
    )


def get_transfer_detail(
    db: Session, transfer_id: uuid.UUID, actor: User
) -> TransferRecordResponse:
    tr = db.execute(
        select(PatientTransfer).where(PatientTransfer.id == transfer_id)
    ).scalar_one_or_none()
    if tr is None:
        raise HTTPException(status_code=404, detail="Transfer record not found.")
    scoped = get_scoped_department(actor)
    if scoped:
        if tr.from_unit.strip().lower() != scoped and tr.to_unit.strip().lower() != scoped:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied for transfers outside your department.",
            )
    return _to_transfer_response(db, tr)


def list_transfer_records(
    db: Session,
    actor: User,
    *,
    transfer_status: TransferStatus | None = None,
    encounter_id: uuid.UUID | None = None,
    department: str | None = None,
    limit: int = 100,
) -> list[TransferRecordResponse]:
    stmt = select(PatientTransfer)
    scoped = get_scoped_department(actor)
    if scoped:
        stmt = stmt.where(
            or_(
                func.lower(PatientTransfer.from_unit) == scoped,
                func.lower(PatientTransfer.to_unit) == scoped,
            )
        )
    if transfer_status is not None:
        stmt = stmt.where(PatientTransfer.status == transfer_status)
    if encounter_id is not None:
        stmt = stmt.where(PatientTransfer.encounter_id == encounter_id)
    if department and department.strip():
        dept_l = department.strip().lower()
        stmt = stmt.where(
            or_(
                func.lower(PatientTransfer.from_unit) == dept_l,
                func.lower(PatientTransfer.to_unit) == dept_l,
            )
        )
    rows = (
        db.execute(stmt.order_by(PatientTransfer.requested_at.desc()).limit(limit))
        .scalars()
        .all()
    )
    return [_to_transfer_response(db, tr) for tr in rows]
