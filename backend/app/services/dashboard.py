"""Dashboard and operational query service backed strictly by PostgreSQL."""

from datetime import datetime, timezone

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.bed import Bed
from app.models.enums import (
    BedAllocationStatus,
    BedRequirement,
    BedStatus,
    CaseStatus,
    EquipmentStatus,
    PriorityLevel,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
    TransferDirection,
    TransferStatus,
)
from app.models.equipment import EquipmentDevice
from app.models.user import User
from app.services.auth import ROLE_LABELS
from app.models.operations import (
    Department,
    EmergencyCase,
    EquipmentItem,
    OperationalActivity,
    PatientTransfer,
    StaffGroup,
)
from app.models.patient import Encounter, Patient
from app.schemas.dashboard import (
    ActivityEventResponse,
    DashboardSummaryResponse,
    DepartmentOccupancyItem,
    EquipmentItemResponse,
    KpiSummary,
    PriorityBreakdownItem,
    QueueCaseResponse,
    StaffGroupResponse,
    TransferResponse,
)
from app.services.beds import expire_stale_holds
from app.services.patient import (
    ACTIVE_ENCOUNTER_STATUSES,
    ENCOUNTER_STATUS_LABELS,
    _compute_wait_minutes,
    _load_bed_context,
    _to_encounter_response,
    priority_rank_expr,
)

PRIORITY_META: tuple[tuple[PriorityLevel, str, str], ...] = (
    (PriorityLevel.P1, "Resuscitation", "Immediate"),
    (PriorityLevel.P2, "Emergent", "≤ 10 min"),
    (PriorityLevel.P3, "Urgent", "≤ 30 min"),
    (PriorityLevel.P4, "Less Urgent", "≤ 60 min"),
)

WAITING_CASE_STATUSES = (
    CaseStatus.TRIAGED,
    CaseStatus.AWAITING_BED,
)


def _bed_status(occupied: int, total: int) -> str:
    if total <= 0:
        return "normal"
    ratio = occupied / total
    if ratio >= 0.9:
        return "critical"
    if ratio >= 0.75:
        return "high"
    return "normal"


def list_bed_occupancy(db: Session) -> list[DepartmentOccupancyItem]:
    rows = db.execute(select(Department).order_by(Department.name)).scalars().all()
    items: list[DepartmentOccupancyItem] = []
    for dept in rows:
        available = max(0, dept.total_beds - dept.occupied_beds)
        status_label = _bed_status(dept.occupied_beds, dept.total_beds)
        items.append(
            DepartmentOccupancyItem(
                id=dept.id,
                code=dept.code,
                department=dept.name,
                occupied=dept.occupied_beds,
                total=dept.total_beds,
                available=available,
                status=status_label,  # type: ignore[arg-type]
            )
        )
    return items


def list_equipment(db: Session) -> list[EquipmentItemResponse]:
    """Aggregate live device availability from `equipment_devices`, with legacy fallback."""
    devices = db.execute(select(EquipmentDevice)).scalars().all()
    if devices:
        buckets: dict[str, dict[str, object]] = {}
        for dev in devices:
            entry = buckets.setdefault(
                dev.category,
                {
                    "id": dev.id,
                    "name": dev.category,
                    "category": dev.category,
                    "available": 0,
                    "in_use": 0,
                    "maintenance": 0,
                    "total": 0,
                },
            )
            entry["total"] = int(entry["total"]) + 1  # type: ignore[arg-type]
            if dev.status == EquipmentStatus.AVAILABLE:
                entry["available"] = int(entry["available"]) + 1  # type: ignore[arg-type]
            elif dev.status in (EquipmentStatus.IN_USE, EquipmentStatus.RESERVED):
                entry["in_use"] = int(entry["in_use"]) + 1  # type: ignore[arg-type]
            else:
                entry["maintenance"] = int(entry["maintenance"]) + 1  # type: ignore[arg-type]
        return [
            EquipmentItemResponse(
                id=entry["id"],  # type: ignore[arg-type]
                name=str(entry["name"]),
                category=str(entry["category"]),
                available=int(entry["available"]),  # type: ignore[arg-type]
                in_use=int(entry["in_use"]),  # type: ignore[arg-type]
                maintenance=int(entry["maintenance"]),  # type: ignore[arg-type]
                total=int(entry["total"]),  # type: ignore[arg-type]
            )
            for entry in sorted(buckets.values(), key=lambda x: str(x["name"]))
        ]

    rows = db.execute(select(EquipmentItem).order_by(EquipmentItem.name)).scalars().all()
    return [
        EquipmentItemResponse(
            id=item.id,
            name=item.name,
            category=item.category,
            available=item.available_count,
            in_use=item.in_use_count,
            maintenance=item.maintenance_count,
            total=item.available_count + item.in_use_count + item.maintenance_count,
        )
        for item in rows
    ]


def list_staff(db: Session) -> list[StaffGroupResponse]:
    """Aggregate live staff availability directly from registered `users` rows."""
    users = db.execute(select(User).order_by(User.role, User.created_at)).scalars().all()
    if users:
        buckets: dict[tuple[str, str], dict[str, object]] = {}
        for u in users:
            role_label = ROLE_LABELS.get(u.role, u.role.value)
            unit = (u.department or "").strip() or "Unassigned"
            key = (role_label, unit)
            entry = buckets.setdefault(
                key,
                {
                    "id": u.id,
                    "role": role_label,
                    "unit": unit,
                    "on_duty": 0,
                    "total": 0,
                    "on_break": 0,
                },
            )
            if u.approval_status == StaffApprovalStatus.APPROVED and u.is_active:
                entry["total"] = int(entry["total"]) + 1  # type: ignore[arg-type]
                if u.availability_status in (
                    StaffAvailabilityStatus.ON_DUTY,
                    StaffAvailabilityStatus.AVAILABLE,
                ):
                    entry["on_duty"] = int(entry["on_duty"]) + 1  # type: ignore[arg-type]
                elif u.availability_status == StaffAvailabilityStatus.ON_BREAK:
                    entry["on_break"] = int(entry["on_break"]) + 1  # type: ignore[arg-type]
            else:
                # Include registered accounts in roster total if no approved peers yet
                entry["total"] = int(entry["total"]) + 1  # type: ignore[arg-type]

        return [
            StaffGroupResponse(
                id=entry["id"],  # type: ignore[arg-type]
                role=str(entry["role"]),
                unit=str(entry["unit"]),
                on_duty=int(entry["on_duty"]),  # type: ignore[arg-type]
                total=int(entry["total"]),  # type: ignore[arg-type]
                on_break=int(entry["on_break"]),  # type: ignore[arg-type]
            )
            for entry in sorted(buckets.values(), key=lambda x: (str(x["role"]), str(x["unit"])))
        ]

    rows = db.execute(select(StaffGroup).order_by(StaffGroup.role_name)).scalars().all()
    return [
        StaffGroupResponse(
            id=group.id,
            role=group.role_name,
            unit=group.unit,
            on_duty=group.on_duty_count,
            total=group.total_count,
            on_break=group.on_break_count,
        )
        for group in rows
    ]


def list_patient_queue(
    db: Session,
    *,
    priority: PriorityLevel | None = None,
    query: str | None = None,
) -> list[QueueCaseResponse]:
    """Legacy emergency_cases query kept for backwards compatibility."""
    stmt = select(EmergencyCase).where(
        EmergencyCase.status.in_(ACTIVE_ENCOUNTER_STATUSES)
    )
    if priority is not None:
        stmt = stmt.where(EmergencyCase.priority == priority)
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                EmergencyCase.case_code.ilike(pattern),
                EmergencyCase.complaint.ilike(pattern),
                EmergencyCase.zone.ilike(pattern),
                EmergencyCase.assigned_role.ilike(pattern),
            )
        )
    stmt = stmt.order_by(
        priority_rank_expr(EmergencyCase.priority),
        EmergencyCase.arrived_at.asc(),
        EmergencyCase.case_code.asc(),
        EmergencyCase.id.asc(),
    )
    rows = db.execute(stmt).scalars().all()
    now = datetime.now(timezone.utc)
    return [
        QueueCaseResponse(
            id=case.id,
            case_id=case.case_code,
            priority=case.priority,
            complaint=case.complaint,
            zone=case.zone,
            arrival_time=case.arrived_at,
            wait_minutes=_compute_wait_minutes(case.arrived_at, now),
            status=ENCOUNTER_STATUS_LABELS.get(case.status, case.status.value),
            assigned_role=case.assigned_role,
            is_synthetic=case.is_synthetic_seed,
        )
        for case in rows
    ]


def list_transfers(db: Session) -> list[TransferResponse]:
    rows = (
        db.execute(select(PatientTransfer).order_by(desc(PatientTransfer.requested_at)))
        .scalars()
        .all()
    )
    disp_ids = {tr.assigned_dispatcher_id for tr in rows if tr.assigned_dispatcher_id}
    disp_map: dict[object, str] = {}
    if disp_ids:
        for u in db.execute(select(User).where(User.id.in_(disp_ids))).scalars().all():
            disp_map[u.id] = u.full_name
    return [
        TransferResponse(
            id=tr.id,
            transfer_code=tr.transfer_code,
            direction=tr.direction,
            from_unit=tr.from_unit,
            to_unit=tr.to_unit,
            priority=tr.priority,
            status=tr.status,
            assigned_dispatcher_id=tr.assigned_dispatcher_id,
            assigned_dispatcher_name=(
                disp_map.get(tr.assigned_dispatcher_id)
                if tr.assigned_dispatcher_id
                else None
            ),
            notes=tr.notes,
            requested_at=tr.requested_at,
            is_synthetic=tr.is_synthetic_seed,
        )
        for tr in rows
    ]


def list_recent_activity(db: Session, limit: int = 20) -> list[ActivityEventResponse]:
    rows = (
        db.execute(
            select(OperationalActivity)
            .order_by(desc(OperationalActivity.created_at))
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return [
        ActivityEventResponse(
            id=event.id,
            category=event.category,
            summary=event.summary,
            actor=event.actor_role,
            tone=event.tone,
            created_at=event.created_at,
            is_synthetic=event.is_synthetic_seed,
        )
        for event in rows
    ]


def _has_any_synthetic_rows(db: Session) -> bool:
    for model in (
        Patient,
        Encounter,
        Department,
        EquipmentItem,
        StaffGroup,
        PatientTransfer,
        OperationalActivity,
    ):
        if (
            db.execute(
                select(model.id).where(model.is_synthetic_seed.is_(True)).limit(1)
            ).first()
            is not None
        ):
            return True
    return False


def get_dashboard_summary(db: Session) -> DashboardSummaryResponse:
    """Aggregate all dashboard metrics directly from real PostgreSQL rows."""
    expire_stale_holds(db, commit=True)
    now = datetime.now(timezone.utc)

    active_encounters = list(
        db.execute(
            select(Encounter)
            .join(Patient, Encounter.patient_id == Patient.id)
            .options(joinedload(Encounter.patient))
            .where(Encounter.status.in_(ACTIVE_ENCOUNTER_STATUSES))
            .order_by(
                priority_rank_expr(Encounter.triage_priority),
                Encounter.arrived_at.asc(),
                Encounter.encounter_code.asc(),
                Encounter.id.asc(),
            )
        )
        .scalars()
        .unique()
        .all()
    )

    priority_counts: dict[PriorityLevel, int] = {level: 0 for level in PriorityLevel}
    waiting_waits: list[int] = []
    awaiting_beds_count = 0
    no_bed_required_count = 0
    for encounter in active_encounters:
        priority_counts[encounter.triage_priority] += 1
        if encounter.status in WAITING_CASE_STATUSES:
            waiting_waits.append(_compute_wait_minutes(encounter.arrived_at, now))
        if encounter.bed_allocation_status == BedAllocationStatus.AWAITING_BED:
            awaiting_beds_count += 1
        if encounter.bed_requirement == BedRequirement.NOT_REQUIRED:
            no_bed_required_count += 1

    total_active = len(active_encounters)
    priority_distribution = [
        PriorityBreakdownItem(
            level=level,
            label=label,
            target_wait=target_wait,
            count=priority_counts[level],
            percentage=(
                round((priority_counts[level] / total_active) * 100)
                if total_active > 0
                else 0
            ),
        )
        for level, label, target_wait in PRIORITY_META
    ]

    bed_occupancy = list_bed_occupancy(db)
    physical_beds = db.execute(select(Bed)).scalars().all()
    if physical_beds:
        total_beds = len(physical_beds)
        available_beds = sum(1 for b in physical_beds if b.status == BedStatus.AVAILABLE)
        held_beds = sum(1 for b in physical_beds if b.status == BedStatus.HELD)
        occupied_beds = sum(1 for b in physical_beds if b.status == BedStatus.OCCUPIED)
    else:
        total_beds = sum(d.total for d in bed_occupancy)
        occupied_beds = sum(d.occupied for d in bed_occupancy)
        available_beds = sum(d.available for d in bed_occupancy)
        held_beds = 0

    occupancy_pct = (
        round((occupied_beds / total_beds) * 100, 1) if total_beds > 0 else 0.0
    )

    pending_transfer_rows = (
        db.execute(
            select(PatientTransfer).where(
                PatientTransfer.status == TransferStatus.PENDING
            )
        )
        .scalars()
        .all()
    )
    incoming = sum(
        1 for t in pending_transfer_rows if t.direction == TransferDirection.INCOMING
    )
    outgoing = sum(
        1 for t in pending_transfer_rows if t.direction == TransferDirection.OUTGOING
    )
    urgent = sum(
        1
        for t in pending_transfer_rows
        if t.priority in (PriorityLevel.P1, PriorityLevel.P2)
    )

    avg_wait = (
        round(sum(waiting_waits) / len(waiting_waits)) if waiting_waits else None
    )

    equipment = list_equipment(db)
    staff = list_staff(db)
    recent_activity = list_recent_activity(db, limit=10)
    beds_by_id, hold_by_enc = _load_bed_context(db, active_encounters)
    queue_responses = [
        _to_encounter_response(
            encounter, now, beds_by_id=beds_by_id, hold_by_enc=hold_by_enc
        )
        for encounter in active_encounters
    ]

    return DashboardSummaryResponse(
        kpis=KpiSummary(
            active_cases=total_active,
            critical_cases=priority_counts[PriorityLevel.P1],
            emergent_cases=priority_counts[PriorityLevel.P2],
            waiting_cases=len(waiting_waits),
            avg_wait_minutes=avg_wait,
            available_beds=available_beds,
            held_beds=held_beds,
            occupied_beds=occupied_beds,
            total_beds=total_beds,
            occupancy_percentage=occupancy_pct,
            patients_awaiting_beds=awaiting_beds_count,
            patients_no_bed_required=no_bed_required_count,
            pending_transfers=len(pending_transfer_rows),
            incoming_transfers=incoming,
            outgoing_transfers=outgoing,
            urgent_transfers=urgent,
        ),
        priority_distribution=priority_distribution,
        bed_occupancy=bed_occupancy,
        equipment=equipment,
        staff=staff,
        patient_queue=queue_responses,
        recent_activity=recent_activity,
        has_synthetic_data=_has_any_synthetic_rows(db),
        generated_at=now,
    )
