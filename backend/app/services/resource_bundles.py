"""Atomic multi-resource bundle allocation, locking, and hold-expiry service.

Implements:
- MED-03: All-or-nothing matching of bed + equipment + qualified staff (lowest IDs first).
- MED-04: Deadlock-free canonical SELECT ... FOR UPDATE locking + partial unique DB index.
- MED-05: Injectable Clock expiry checked inline inside confirm, hold, and explicit sweep.
"""

from datetime import datetime, timedelta, timezone
import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import get_clock
from app.models.bed import Bed, BedAllocationHistory, BedHold, BedWaitingListEntry
from app.models.enums import (
    ActivityTone,
    BedAllocationStatus,
    BedHoldStatus,
    BedRequirement,
    BedStatus,
    CaseStatus,
    EquipmentStatus,
    ResourceHoldStatus,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
    WaitingListStatus,
)
from app.models.equipment import EquipmentDevice
from app.models.operations import OperationalActivity
from app.models.patient import Encounter, Patient
from app.models.resource_bundle import ResourceBundle, ResourceBundleItem
from app.models.user import User
from app.schemas.resource_bundle import (
    ExpireOverdueBundlesResponse,
    ResourceBundleHoldRequest,
    ResourceBundleItemResponse,
    ResourceBundleResponse,
)
from app.services.auth import ROLE_LABELS
from app.services.outbox import enqueue_outbox_event
from app.services.patient import assert_department_access, get_scoped_department


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _generate_bundle_code(now: datetime) -> str:
    return f"BND-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


def _active_reserved_ids(db: Session, resource_type: str) -> set[uuid.UUID]:
    rows = (
        db.execute(
            select(ResourceBundleItem.resource_id).where(
                ResourceBundleItem.resource_type == resource_type,
                ResourceBundleItem.is_active.is_(True),
            )
        )
        .scalars()
        .all()
    )
    return set(rows)


def _release_bundle_resources(
    db: Session,
    bundle: ResourceBundle,
    *,
    new_status: ResourceHoldStatus,
    now: datetime,
    actor: User | None,
    reason_text: str,
) -> None:
    """Release every active reservation in a bundle atomically."""
    items = (
        db.execute(
            select(ResourceBundleItem).where(ResourceBundleItem.bundle_id == bundle.id)
        )
        .scalars()
        .all()
    )
    for item in items:
        if not item.is_active:
            continue
        item.is_active = False
        item.released_at = now

        if item.resource_type == "bed":
            bed = db.execute(
                select(Bed).where(Bed.id == item.resource_id).with_for_update()
            ).scalar_one_or_none()
            if bed and bed.status == BedStatus.HELD:
                bed.status = BedStatus.AVAILABLE
                if bed.current_encounter_id == bundle.encounter_id:
                    bed.current_encounter_id = None
        elif item.resource_type == "equipment":
            dev = db.execute(
                select(EquipmentDevice)
                .where(EquipmentDevice.id == item.resource_id)
                .with_for_update()
            ).scalar_one_or_none()
            if dev and dev.status == EquipmentStatus.RESERVED:
                dev.status = EquipmentStatus.AVAILABLE
        # Staff reservation is tracked exclusively via resource_bundle_items.is_active;
        # releasing makes the staff member immediately eligible for new bundles.

    bundle.status = new_status
    if new_status == ResourceHoldStatus.EXPIRED:
        bundle.expired_at = now
    elif new_status == ResourceHoldStatus.CANCELLED:
        bundle.cancelled_at = now

    encounter = db.execute(
        select(Encounter).where(Encounter.id == bundle.encounter_id).with_for_update()
    ).scalar_one_or_none()
    if encounter and encounter.bed_allocation_status == BedAllocationStatus.HELD:
        encounter.bed_allocation_status = BedAllocationStatus.AWAITING_BED
        encounter.status = CaseStatus.AWAITING_BED

    db.add(
        OperationalActivity(
            category="Bundle",
            summary=f"[{bundle.bundle_code}] {reason_text}"[:300],
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value) if actor else "System Clock",
            tone=ActivityTone.WARNING if new_status == ResourceHoldStatus.EXPIRED else ActivityTone.INFO,
            actor_user_id=actor.id if actor else None,
            is_synthetic_seed=False,
        )
    )
    enqueue_outbox_event(
        db,
        event_type=(
            "bundle.expired"
            if new_status == ResourceHoldStatus.EXPIRED
            else "bundle.cancelled"
        ),
        aggregate_type="resource_bundle",
        aggregate_id=bundle.id,
        department=bundle.department,
        payload={
            "bundle_code": bundle.bundle_code,
            "encounter_id": str(bundle.encounter_id),
            "status": new_status.value,
        },
    )


def expire_overdue_resource_bundles(
    db: Session,
    *,
    commit: bool = True,
    actor: User | None = None,
) -> ExpireOverdueBundlesResponse:
    """Expire every HELD bundle whose expires_at <= injected clock now."""
    now = get_clock().now()
    # Fast read-only probe avoids FOR UPDATE lock contention when no holds are overdue.
    has_overdue = db.execute(
        select(ResourceBundle.id)
        .where(
            ResourceBundle.status == ResourceHoldStatus.HELD,
            ResourceBundle.expires_at <= now,
        )
        .limit(1)
    ).first()
    if has_overdue is None:
        return ExpireOverdueBundlesResponse(expired_count=0, expired_bundle_codes=[])

    overdue = (
        db.execute(
            select(ResourceBundle)
            .where(
                ResourceBundle.status == ResourceHoldStatus.HELD,
                ResourceBundle.expires_at <= now,
            )
            .with_for_update()
        )
        .scalars()
        .all()
    )
    codes: list[str] = []
    for bundle in overdue:
        _release_bundle_resources(
            db,
            bundle,
            new_status=ResourceHoldStatus.EXPIRED,
            now=now,
            actor=actor,
            reason_text="Hold expired automatically; bed, equipment, and staff released.",
        )
        codes.append(bundle.bundle_code)
    if overdue and commit:
        db.commit()
    return ExpireOverdueBundlesResponse(expired_count=len(codes), expired_bundle_codes=codes)


def _to_bundle_response(db: Session, bundle: ResourceBundle) -> ResourceBundleResponse:
    enc = db.execute(select(Encounter).where(Encounter.id == bundle.encounter_id)).scalar_one()
    pat = db.execute(select(Patient).where(Patient.id == bundle.patient_id)).scalar_one()
    items = (
        db.execute(
            select(ResourceBundleItem)
            .where(ResourceBundleItem.bundle_id == bundle.id)
            .order_by(ResourceBundleItem.resource_type, ResourceBundleItem.resource_code)
        )
        .scalars()
        .all()
    )
    eq_cats = (
        [c.strip() for c in bundle.required_equipment_categories.split(",") if c.strip()]
        if bundle.required_equipment_categories
        else []
    )
    return ResourceBundleResponse(
        id=bundle.id,
        bundle_code=bundle.bundle_code,
        encounter_id=bundle.encounter_id,
        encounter_code=enc.encounter_code,
        patient_id=bundle.patient_id,
        patient_code=pat.patient_code,
        department=bundle.department,
        required_bed_category=bundle.required_bed_category,
        required_equipment_categories=eq_cats,
        required_staff_role=bundle.required_staff_role,
        status=bundle.status,
        created_at=bundle.created_at,
        expires_at=bundle.expires_at,
        confirmed_at=bundle.confirmed_at,
        cancelled_at=bundle.cancelled_at,
        expired_at=bundle.expired_at,
        notes=bundle.notes,
        items=[
            ResourceBundleItemResponse(
                id=i.id,
                resource_type=i.resource_type,
                resource_id=i.resource_id,
                resource_code=i.resource_code,
                resource_label=i.resource_label,
                is_active=i.is_active,
                released_at=i.released_at,
            )
            for i in items
        ],
    )


def _ensure_waiting_list_row(db: Session, encounter: Encounter) -> None:
    existing = db.execute(
        select(BedWaitingListEntry).where(BedWaitingListEntry.encounter_id == encounter.id)
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            BedWaitingListEntry(
                encounter_id=encounter.id,
                patient_id=encounter.patient_id,
                required_department=encounter.department,
                required_bed_type=encounter.required_bed_category or "Standard",
                clinical_priority=encounter.triage_priority,
                status=WaitingListStatus.WAITING,
            )
        )
    elif existing.status in (WaitingListStatus.CANCELLED, WaitingListStatus.BED_AVAILABLE):
        existing.status = WaitingListStatus.WAITING


def hold_resource_bundle(
    db: Session,
    payload: ResourceBundleHoldRequest,
    actor: User,
) -> ResourceBundleResponse:
    """Atomically match and hold bed + equipment + qualified staff (lowest IDs first).

    Lock order (deadlock prevention):
        1. Encounter
        2. Bed (ordered by bed_code, id)
        3. EquipmentDevice (categories sorted; ordered by equipment_code, id)
        4. User staff (ordered by staff_code, id)
    """
    now = get_clock().now()
    # Clean up overdue holds first inside this transaction before checking capacity.
    expire_overdue_resource_bundles(db, commit=True, actor=actor)

    try:
        # 1. Lock Encounter (no outer joins — PostgreSQL rejects FOR UPDATE on outer joins)
        encounter = db.execute(
            select(Encounter)
            .where(Encounter.id == payload.encounter_id)
            .with_for_update()
        ).scalar_one_or_none()
        if encounter is None:
            raise HTTPException(status_code=404, detail="Encounter not found.")
        assert_department_access(actor, encounter.department)

        existing_active_bundle = db.execute(
            select(ResourceBundle).where(
                ResourceBundle.encounter_id == encounter.id,
                ResourceBundle.status.in_((ResourceHoldStatus.HELD, ResourceHoldStatus.CONFIRMED)),
            )
        ).scalar_one_or_none()
        if existing_active_bundle is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Encounter already has an active resource bundle ({existing_active_bundle.bundle_code}).",
            )

        selected_bed: Bed | None = None
        selected_equipment: list[EquipmentDevice] = []
        selected_staff: User | None = None
        missing_reasons: list[str] = []

        # 2. Match & lock Bed (lowest bed_code, id first)
        if payload.require_bed:
            reserved_beds = _active_reserved_ids(db, "bed")
            held_bed_ids = set(
                db.execute(
                    select(BedHold.bed_id).where(BedHold.status == BedHoldStatus.ACTIVE)
                ).scalars().all()
            )
            bed_stmt = select(Bed).where(
                func.lower(Bed.department) == encounter.department.strip().lower(),
                Bed.status == BedStatus.AVAILABLE,
            )
            target_cat = (payload.bed_category or encounter.required_bed_category or "").strip()
            if target_cat:
                bed_stmt = bed_stmt.where(func.lower(Bed.bed_category) == target_cat.lower())
            bed_candidates = (
                db.execute(
                    bed_stmt.order_by(Bed.bed_code.asc(), Bed.id.asc()).with_for_update()
                )
                .scalars()
                .all()
            )
            for candidate in bed_candidates:
                if (
                    candidate.status == BedStatus.AVAILABLE
                    and candidate.id not in reserved_beds
                    and candidate.id not in held_bed_ids
                ):
                    selected_bed = candidate
                    break
            if selected_bed is None:
                missing_reasons.append(
                    f"bed ({target_cat or 'any category'}) in {encounter.department}"
                )

        # 3. Match & lock Equipment in the encounter's department
        #    (sorted categories; lowest equipment_code, id first)
        normalized_cats = sorted(
            [c.strip() for c in payload.equipment_categories if c and c.strip()],
            key=lambda s: s.lower(),
        )
        encounter_dept_key = encounter.department.strip().lower()
        if normalized_cats:
            reserved_eq = _active_reserved_ids(db, "equipment")
            picked_eq_ids: set[uuid.UUID] = set()
            for cat in normalized_cats:
                eq_candidates = (
                    db.execute(
                        select(EquipmentDevice)
                        .where(
                            func.lower(EquipmentDevice.department) == encounter_dept_key,
                            func.lower(EquipmentDevice.category) == cat.lower(),
                            EquipmentDevice.status == EquipmentStatus.AVAILABLE,
                        )
                        .order_by(EquipmentDevice.equipment_code.asc(), EquipmentDevice.id.asc())
                        .with_for_update()
                    )
                    .scalars()
                    .all()
                )
                matched_dev = next(
                    (
                        d
                        for d in eq_candidates
                        if d.department.strip().lower() == encounter_dept_key
                        and d.status == EquipmentStatus.AVAILABLE
                        and d.id not in reserved_eq
                        and d.id not in picked_eq_ids
                    ),
                    None,
                )
                if matched_dev is None:
                    missing_reasons.append(f"equipment ({cat}) in {encounter.department}")
                else:
                    picked_eq_ids.add(matched_dev.id)
                    selected_equipment.append(matched_dev)

        # 4. Match & lock Qualified Staff (lowest staff_code, id first)
        if payload.staff_role is not None:
            reserved_staff = _active_reserved_ids(db, "staff")
            staff_candidates = (
                db.execute(
                    select(User)
                    .where(
                        User.role == payload.staff_role,
                        func.lower(User.department) == encounter.department.strip().lower(),
                        User.approval_status == StaffApprovalStatus.APPROVED,
                        User.is_active.is_(True),
                        User.availability_status.in_(
                            (StaffAvailabilityStatus.ON_DUTY, StaffAvailabilityStatus.AVAILABLE)
                        ),
                    )
                    .order_by(User.staff_code.asc(), User.id.asc())
                    .with_for_update()
                )
                .scalars()
                .all()
            )
            selected_staff = next(
                (s for s in staff_candidates if s.id not in reserved_staff),
                None,
            )
            if selected_staff is None:
                missing_reasons.append(
                    f"qualified {ROLE_LABELS.get(payload.staff_role, payload.staff_role.value)} in {encounter.department}"
                )

        # ALL-OR-NOTHING CHECK (MED-03): if ANY component is missing, reserve NOTHING.
        if missing_reasons:
            db.rollback()
            # In a clean transaction, record waiting-list state without holding any resource.
            enc_wait = db.execute(
                select(Encounter).where(Encounter.id == payload.encounter_id)
            ).scalar_one()
            enc_wait.bed_requirement = BedRequirement.REQUIRED if payload.require_bed else enc_wait.bed_requirement
            enc_wait.bed_allocation_status = BedAllocationStatus.AWAITING_BED
            enc_wait.status = CaseStatus.AWAITING_BED
            _ensure_waiting_list_row(db, enc_wait)
            db.add(
                OperationalActivity(
                    category="Bundle",
                    summary=f"Bundle request rejected for {enc_wait.encounter_code}: unavailable {', '.join(missing_reasons)}."[:300],
                    actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
                    tone=ActivityTone.WARNING,
                    actor_user_id=actor.id,
                    is_synthetic_seed=False,
                )
            )
            enqueue_outbox_event(
                db,
                event_type="waiting_list.added",
                aggregate_type="encounter",
                aggregate_id=enc_wait.id,
                department=enc_wait.department,
                aggregate_version=enc_wait.version,
                payload={
                    "encounter_code": enc_wait.encounter_code,
                    "department": enc_wait.department,
                    "reason": ", ".join(missing_reasons)[:200],
                },
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot hold bundle; unavailable resource(s): {', '.join(missing_reasons)}. No resources were reserved.",
            )

        # Reserve every matched resource atomically inside this single transaction.
        expires_at = now + timedelta(minutes=payload.hold_minutes)
        bundle = ResourceBundle(
            bundle_code=_generate_bundle_code(now),
            encounter_id=encounter.id,
            patient_id=encounter.patient_id,
            department=encounter.department,
            required_bed_category=(payload.bed_category or encounter.required_bed_category or None),
            required_equipment_categories=", ".join(normalized_cats) if normalized_cats else None,
            required_staff_role=payload.staff_role.value if payload.staff_role else None,
            status=ResourceHoldStatus.HELD,
            created_by_user_id=actor.id,
            created_at=now,
            expires_at=expires_at,
            notes=(payload.notes or "").strip() or None,
        )
        db.add(bundle)
        db.flush()

        if selected_bed is not None:
            selected_bed.status = BedStatus.HELD
            selected_bed.current_encounter_id = encounter.id
            db.add(
                ResourceBundleItem(
                    bundle_id=bundle.id,
                    resource_type="bed",
                    resource_id=selected_bed.id,
                    resource_code=selected_bed.bed_code,
                    resource_label=f"{selected_bed.department} ({selected_bed.bed_category})",
                    is_active=True,
                    created_at=now,
                )
            )
            encounter.bed_requirement = BedRequirement.REQUIRED
            encounter.bed_allocation_status = BedAllocationStatus.HELD

        for dev in selected_equipment:
            dev.status = EquipmentStatus.RESERVED
            db.add(
                ResourceBundleItem(
                    bundle_id=bundle.id,
                    resource_type="equipment",
                    resource_id=dev.id,
                    resource_code=dev.equipment_code,
                    resource_label=f"{dev.name} ({dev.category})",
                    is_active=True,
                    created_at=now,
                )
            )

        if selected_staff is not None:
            db.add(
                ResourceBundleItem(
                    bundle_id=bundle.id,
                    resource_type="staff",
                    resource_id=selected_staff.id,
                    resource_code=selected_staff.staff_code or str(selected_staff.id)[:8],
                    resource_label=f"{selected_staff.full_name} ({ROLE_LABELS.get(selected_staff.role, selected_staff.role.value)})",
                    is_active=True,
                    created_at=now,
                )
            )

        db.add(
            OperationalActivity(
                category="Bundle",
                summary=f"Held bundle {bundle.bundle_code} for {encounter.encounter_code} until {expires_at.isoformat()}.",
                actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
                tone=ActivityTone.INFO,
                actor_user_id=actor.id,
                is_synthetic_seed=False,
            )
        )
        enqueue_outbox_event(
            db,
            event_type="bundle.held",
            aggregate_type="resource_bundle",
            aggregate_id=bundle.id,
            department=bundle.department,
            payload={
                "bundle_code": bundle.bundle_code,
                "encounter_code": encounter.encounter_code,
                "status": ResourceHoldStatus.HELD.value,
                "expires_at": expires_at.isoformat(),
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent allocation conflict: one or more resources were just reserved by another request.",
        ) from exc

    db.refresh(bundle)
    return _to_bundle_response(db, bundle)


def confirm_resource_bundle(
    db: Session,
    bundle_id: uuid.UUID,
    actor: User,
) -> ResourceBundleResponse:
    """Confirm an active HELD bundle. Rejects & releases immediately if expired (MED-05)."""
    now = get_clock().now()
    bundle = db.execute(
        select(ResourceBundle).where(ResourceBundle.id == bundle_id).with_for_update()
    ).scalar_one_or_none()
    if bundle is None:
        raise HTTPException(status_code=404, detail="Resource bundle not found.")
    assert_department_access(actor, bundle.department)

    if bundle.status != ResourceHoldStatus.HELD:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot confirm bundle in status '{bundle.status.value}'. Only active HELD bundles can be confirmed.",
        )

    # Inline expiry check using injectable clock — never rely only on a background job.
    if now >= _as_utc(bundle.expires_at):
        _release_bundle_resources(
            db,
            bundle,
            new_status=ResourceHoldStatus.EXPIRED,
            now=now,
            actor=actor,
            reason_text="Stale confirmation rejected; hold expired and resources released.",
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Hold {bundle.bundle_code} has expired and all reserved resources have been released.",
        )

    encounter = db.execute(
        select(Encounter).where(Encounter.id == bundle.encounter_id).with_for_update()
    ).scalar_one()
    items = (
        db.execute(
            select(ResourceBundleItem).where(ResourceBundleItem.bundle_id == bundle.id)
        )
        .scalars()
        .all()
    )

    confirmed_bed_code: str | None = None
    for item in items:
        if item.resource_type == "bed":
            bed = db.execute(
                select(Bed).where(Bed.id == item.resource_id).with_for_update()
            ).scalar_one()
            bed.status = BedStatus.OCCUPIED
            bed.current_encounter_id = encounter.id
            encounter.assigned_bed_id = bed.id
            encounter.bed_allocation_status = BedAllocationStatus.ASSIGNED
            encounter.status = CaseStatus.IN_TREATMENT
            confirmed_bed_code = bed.bed_code
        elif item.resource_type == "equipment":
            dev = db.execute(
                select(EquipmentDevice)
                .where(EquipmentDevice.id == item.resource_id)
                .with_for_update()
            ).scalar_one()
            dev.status = EquipmentStatus.IN_USE

    bundle.status = ResourceHoldStatus.CONFIRMED
    bundle.confirmed_at = now

    wl = db.execute(
        select(BedWaitingListEntry).where(BedWaitingListEntry.encounter_id == encounter.id)
    ).scalar_one_or_none()
    if wl and wl.status in (WaitingListStatus.WAITING, WaitingListStatus.BED_AVAILABLE):
        wl.status = WaitingListStatus.ALLOCATED

    if confirmed_bed_code:
        db.add(
            BedAllocationHistory(
                encounter_id=encounter.id,
                patient_id=encounter.patient_id,
                action="bundle_confirmed",
                new_bed_code=confirmed_bed_code,
                staff_user_id=actor.id,
                staff_name=actor.full_name,
                allocated_at=now,
                notes=f"Confirmed bundle {bundle.bundle_code}.",
            )
        )

    db.add(
        OperationalActivity(
            category="Bundle",
            summary=f"Confirmed bundle {bundle.bundle_code} for {encounter.encounter_code}.",
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=ActivityTone.SUCCESS,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )
    enqueue_outbox_event(
        db,
        event_type="bundle.confirmed",
        aggregate_type="resource_bundle",
        aggregate_id=bundle.id,
        department=bundle.department,
        payload={
            "bundle_code": bundle.bundle_code,
            "encounter_code": encounter.encounter_code,
            "bed_code": confirmed_bed_code,
            "status": ResourceHoldStatus.CONFIRMED.value,
        },
    )
    if confirmed_bed_code:
        enqueue_outbox_event(
            db,
            event_type="bed.assigned",
            aggregate_type="encounter",
            aggregate_id=encounter.id,
            department=bundle.department,
            aggregate_version=encounter.version,
            payload={
                "encounter_code": encounter.encounter_code,
                "bed_code": confirmed_bed_code,
                "bundle_code": bundle.bundle_code,
            },
        )
    db.commit()
    db.refresh(bundle)
    return _to_bundle_response(db, bundle)


def cancel_resource_bundle(
    db: Session,
    bundle_id: uuid.UUID,
    actor: User,
) -> ResourceBundleResponse:
    """Cancel an active HELD bundle and release all reserved resources."""
    now = get_clock().now()
    bundle = db.execute(
        select(ResourceBundle).where(ResourceBundle.id == bundle_id).with_for_update()
    ).scalar_one_or_none()
    if bundle is None:
        raise HTTPException(status_code=404, detail="Resource bundle not found.")
    assert_department_access(actor, bundle.department)

    if bundle.status != ResourceHoldStatus.HELD:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only HELD bundles can be cancelled (current status: {bundle.status.value}).",
        )

    _release_bundle_resources(
        db,
        bundle,
        new_status=ResourceHoldStatus.CANCELLED,
        now=now,
        actor=actor,
        reason_text="Hold cancelled by staff; all reserved resources released.",
    )
    db.commit()
    db.refresh(bundle)
    return _to_bundle_response(db, bundle)


def get_resource_bundle(
    db: Session,
    bundle_id: uuid.UUID,
    actor: User,
) -> ResourceBundleResponse:
    expire_overdue_resource_bundles(db, commit=True)
    bundle = db.execute(
        select(ResourceBundle).where(ResourceBundle.id == bundle_id)
    ).scalar_one_or_none()
    if bundle is None:
        raise HTTPException(status_code=404, detail="Resource bundle not found.")
    assert_department_access(actor, bundle.department)
    return _to_bundle_response(db, bundle)


def list_resource_bundles(
    db: Session,
    actor: User,
    *,
    encounter_id: uuid.UUID | None = None,
    hold_status: ResourceHoldStatus | None = None,
) -> list[ResourceBundleResponse]:
    expire_overdue_resource_bundles(db, commit=True)
    stmt = select(ResourceBundle)
    scoped = get_scoped_department(actor)
    if scoped:
        stmt = stmt.where(func.lower(ResourceBundle.department) == scoped)
    if encounter_id is not None:
        stmt = stmt.where(ResourceBundle.encounter_id == encounter_id)
    if hold_status is not None:
        stmt = stmt.where(ResourceBundle.status == hold_status)
    rows = db.execute(stmt.order_by(ResourceBundle.created_at.desc())).scalars().all()
    return [_to_bundle_response(db, b) for b in rows]
