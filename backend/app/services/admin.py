"""Admin overview, role/permission management, reports/CSV export, and transfer management."""

import csv
from datetime import date, datetime, time, timezone
import io
import secrets
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.bed import Bed
from app.models.enums import (
    ActivityTone,
    BedAllocationStatus,
    BedStatus,
    EquipmentStatus,
    HospitalRole,
    PriorityLevel,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
    TransferStatus,
)
from app.models.equipment import EquipmentDevice
from app.models.operations import Department, OperationalActivity, PatientTransfer
from app.models.patient import Encounter, Patient
from app.models.role_permission import RolePermission
from app.models.user import User
from app.schemas.admin import (
    AdminOverviewResponse,
    AdminReportResponse,
    PermissionCatalogItem,
    RolePermissionEntry,
    RolePermissionsMatrixResponse,
    TransferCreateRequest,
    TransferUpdateRequest,
    UpdateRolePermissionsRequest,
)
from app.schemas.dashboard import PriorityBreakdownItem, TransferResponse
from app.services.auth import ROLE_LABELS
from app.services.beds import expire_stale_holds, list_departments_with_occupancy
from app.services.dashboard import PRIORITY_META, list_equipment, list_recent_activity
from app.services.patient import ACTIVE_ENCOUNTER_STATUSES

CONFIGURABLE_ROLES: tuple[HospitalRole, ...] = (
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.PHYSICIAN,
    HospitalRole.TRIAGE_NURSE,
    HospitalRole.AMBULANCE_DISPATCHER,
    HospitalRole.SUPPLY_MANAGER,
)

PERMISSION_CATALOG: list[PermissionCatalogItem] = [
    PermissionCatalogItem(key="emergency_intake", label="Emergency Intake", description="Register incoming emergency patients and encounters."),
    PermissionCatalogItem(key="patient_view", label="Patient Management", description="View patient profiles and queue details."),
    PermissionCatalogItem(key="triage_assign", label="Triage Assessment", description="Manually assign clinical triage priority (P1–P4)."),
    PermissionCatalogItem(key="bed_allocate", label="Bed Allocation", description="Hold, confirm, transfer, and release hospital beds."),
    PermissionCatalogItem(key="bed_manage", label="Department & Bed Setup", description="Add, edit, or safely remove beds and departments."),
    PermissionCatalogItem(key="equipment_request", label="Equipment Requests", description="Request and use medical equipment."),
    PermissionCatalogItem(key="equipment_manage", label="Equipment Inventory", description="Register, maintain, and update equipment inventory."),
    PermissionCatalogItem(key="transfers_manage", label="Patient Transfers", description="Create, update, and dispatch patient transfers."),
    PermissionCatalogItem(key="staff_directory", label="Staff Directory", description="View approved and active hospital staff."),
    PermissionCatalogItem(key="reports_audit", label="Reports & Audit Logs", description="View operational reports and audit activity."),
]

DEFAULT_ROLE_PERMISSIONS: dict[HospitalRole, set[str]] = {
    HospitalRole.EMERGENCY_COORDINATOR: {
        "emergency_intake", "patient_view", "triage_assign", "bed_allocate",
        "bed_manage", "equipment_request", "equipment_manage",
        "transfers_manage", "staff_directory", "reports_audit",
    },
    HospitalRole.PHYSICIAN: {
        "emergency_intake", "patient_view", "triage_assign", "bed_allocate",
        "equipment_request", "staff_directory", "reports_audit",
    },
    HospitalRole.TRIAGE_NURSE: {
        "emergency_intake", "patient_view", "triage_assign", "bed_allocate",
        "equipment_request", "staff_directory",
    },
    HospitalRole.AMBULANCE_DISPATCHER: {
        "patient_view", "transfers_manage", "staff_directory",
    },
    HospitalRole.SUPPLY_MANAGER: {
        "equipment_request", "equipment_manage", "staff_directory",
    },
}


def get_admin_overview(db: Session) -> AdminOverviewResponse:
    """Compute real-time hospital administration metrics strictly from PostgreSQL."""
    expire_stale_holds(db, commit=True)
    now = datetime.now(timezone.utc)

    total_patients = int(db.execute(select(func.count(Patient.id))).scalar_one())

    users = db.execute(select(User)).scalars().all()
    total_staff = len(users)
    pending_staff = sum(1 for u in users if u.approval_status == StaffApprovalStatus.PENDING)
    approved_staff = sum(1 for u in users if u.approval_status == StaffApprovalStatus.APPROVED)
    active_staff = sum(1 for u in users if u.is_active)
    inactive_staff = sum(1 for u in users if not u.is_active)
    on_duty_staff = sum(
        1
        for u in users
        if u.is_active
        and u.approval_status == StaffApprovalStatus.APPROVED
        and u.availability_status in (StaffAvailabilityStatus.ON_DUTY, StaffAvailabilityStatus.AVAILABLE)
    )
    off_duty_staff = sum(1 for u in users if u.availability_status == StaffAvailabilityStatus.OFF_DUTY)
    on_leave_staff = sum(1 for u in users if u.availability_status == StaffAvailabilityStatus.ON_LEAVE)

    beds = db.execute(select(Bed)).scalars().all()
    total_beds = len(beds)
    available_beds = sum(1 for b in beds if b.status == BedStatus.AVAILABLE)
    occupied_beds = sum(1 for b in beds if b.status == BedStatus.OCCUPIED)
    held_beds = sum(1 for b in beds if b.status == BedStatus.HELD)
    maintenance_beds = sum(1 for b in beds if b.status == BedStatus.MAINTENANCE)

    devices = db.execute(select(EquipmentDevice)).scalars().all()
    total_equipment = len(devices)
    available_equipment = sum(1 for d in devices if d.status == EquipmentStatus.AVAILABLE)
    in_use_equipment = sum(
        1 for d in devices if d.status in (EquipmentStatus.IN_USE, EquipmentStatus.RESERVED)
    )
    maintenance_equipment = sum(1 for d in devices if d.status == EquipmentStatus.UNDER_MAINTENANCE)

    active_encounters = (
        db.execute(select(Encounter).where(Encounter.status.in_(ACTIVE_ENCOUNTER_STATUSES)))
        .scalars()
        .all()
    )
    awaiting_beds = sum(
        1 for e in active_encounters if e.bed_allocation_status == BedAllocationStatus.AWAITING_BED
    )
    prio_counts: dict[PriorityLevel, int] = {level: 0 for level in PriorityLevel}
    for enc in active_encounters:
        prio_counts[enc.triage_priority] += 1
    total_active = len(active_encounters)
    priority_distribution = [
        PriorityBreakdownItem(
            level=level,
            label=label,
            target_wait=target_wait,
            count=prio_counts[level],
            percentage=round((prio_counts[level] / total_active) * 100) if total_active > 0 else 0,
        )
        for level, label, target_wait in PRIORITY_META
    ]

    pending_transfers = int(
        db.execute(
            select(func.count(PatientTransfer.id)).where(
                PatientTransfer.status == TransferStatus.PENDING
            )
        ).scalar_one()
    )

    return AdminOverviewResponse(
        total_patients=total_patients,
        active_emergency_cases=total_active,
        total_staff=total_staff,
        pending_staff_approvals=pending_staff,
        approved_staff=approved_staff,
        active_staff=active_staff,
        inactive_staff=inactive_staff,
        on_duty_staff=on_duty_staff,
        off_duty_staff=off_duty_staff,
        on_leave_staff=on_leave_staff,
        total_beds=total_beds,
        available_beds=available_beds,
        occupied_beds=occupied_beds,
        held_beds=held_beds,
        maintenance_beds=maintenance_beds,
        patients_awaiting_beds=awaiting_beds,
        total_equipment=total_equipment,
        available_equipment=available_equipment,
        in_use_equipment=in_use_equipment,
        maintenance_equipment=maintenance_equipment,
        pending_transfers=pending_transfers,
        priority_distribution=priority_distribution,
        equipment_summary=list_equipment(db),
        recent_audit_logs=list_recent_activity(db, limit=15),
        generated_at=now,
    )


def _ensure_role_permissions_seeded(db: Session) -> None:
    existing = {
        (rp.role, rp.permission_key)
        for rp in db.execute(select(RolePermission)).scalars().all()
    }
    added = False
    for role in CONFIGURABLE_ROLES:
        defaults = DEFAULT_ROLE_PERMISSIONS.get(role, set())
        for perm in PERMISSION_CATALOG:
            if (role, perm.key) not in existing:
                db.add(
                    RolePermission(
                        role=role,
                        permission_key=perm.key,
                        is_allowed=perm.key in defaults,
                    )
                )
                added = True
    if added:
        db.commit()


def list_role_permissions(db: Session) -> RolePermissionsMatrixResponse:
    _ensure_role_permissions_seeded(db)
    rows = db.execute(select(RolePermission)).scalars().all()
    by_role: dict[HospitalRole, dict[str, bool]] = {r: {} for r in CONFIGURABLE_ROLES}
    for rp in rows:
        if rp.role in by_role:
            by_role[rp.role][rp.permission_key] = bool(rp.is_allowed)
    return RolePermissionsMatrixResponse(
        catalog=PERMISSION_CATALOG,
        roles=[
            RolePermissionEntry(
                role=role,
                role_label=ROLE_LABELS.get(role, role.value),
                permissions=by_role[role],
            )
            for role in CONFIGURABLE_ROLES
        ],
    )


def update_role_permissions(
    db: Session,
    role: HospitalRole,
    payload: UpdateRolePermissionsRequest,
    actor: User,
) -> RolePermissionEntry:
    if role not in CONFIGURABLE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Permissions can only be configured for the five hospital staff roles.",
        )
    valid_keys = {p.key for p in PERMISSION_CATALOG}
    _ensure_role_permissions_seeded(db)

    rows = (
        db.execute(select(RolePermission).where(RolePermission.role == role))
        .scalars()
        .all()
    )
    row_map = {r.permission_key: r for r in rows}
    changes: list[str] = []
    for key, allowed in payload.permissions.items():
        if key not in valid_keys:
            continue
        target = row_map.get(key)
        if target and bool(target.is_allowed) != bool(allowed):
            target.is_allowed = bool(allowed)
            target.updated_by_user_id = actor.id
            changes.append(f"{key}={'ON' if allowed else 'OFF'}")

    if changes:
        db.add(
            OperationalActivity(
                category="Permissions",
                summary=(
                    f"Updated permissions for {ROLE_LABELS.get(role, role.value)}: "
                    f"{', '.join(changes)}."
                )[:300],
                actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
                tone=ActivityTone.INFO,
                actor_user_id=actor.id,
                is_synthetic_seed=False,
            )
        )
    db.commit()
    refreshed = (
        db.execute(select(RolePermission).where(RolePermission.role == role))
        .scalars()
        .all()
    )
    return RolePermissionEntry(
        role=role,
        role_label=ROLE_LABELS.get(role, role.value),
        permissions={r.permission_key: bool(r.is_allowed) for r in refreshed},
    )


def _date_bounds(
    start_date: date | None, end_date: date | None
) -> tuple[datetime | None, datetime | None]:
    start_dt = datetime.combine(start_date, time.min, tzinfo=timezone.utc) if start_date else None
    end_dt = datetime.combine(end_date, time.max, tzinfo=timezone.utc) if end_date else None
    return start_dt, end_dt


def generate_admin_report(
    db: Session,
    report_type: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> AdminReportResponse:
    now = datetime.now(timezone.utc)
    start_dt, end_dt = _date_bounds(start_date, end_date)
    rtype = report_type.strip().lower()

    if rtype == "patients":
        stmt = select(Patient).order_by(desc(Patient.registered_at))
        if start_dt:
            stmt = stmt.where(Patient.registered_at >= start_dt)
        if end_dt:
            stmt = stmt.where(Patient.registered_at <= end_dt)
        items = db.execute(stmt).scalars().all()
        return AdminReportResponse(
            report_type="patients",
            title="Patient Registration Report",
            columns=["patient_code", "full_name", "age", "gender", "contact_number", "registered_at"],
            rows=[
                {
                    "patient_code": p.patient_code,
                    "full_name": p.full_name,
                    "age": p.age,
                    "gender": p.gender.value,
                    "contact_number": p.contact_number,
                    "registered_at": p.registered_at.isoformat(),
                }
                for p in items
            ],
            summary={"total_records": len(items)},
            generated_at=now,
        )

    if rtype == "emergencies":
        stmt = select(Encounter, Patient).join(Patient, Encounter.patient_id == Patient.id).order_by(desc(Encounter.arrived_at))
        if start_dt:
            stmt = stmt.where(Encounter.arrived_at >= start_dt)
        if end_dt:
            stmt = stmt.where(Encounter.arrived_at <= end_dt)
        pairs = db.execute(stmt).all()
        return AdminReportResponse(
            report_type="emergencies",
            title="Emergency Cases Report",
            columns=["encounter_code", "patient_code", "patient_name", "department", "priority", "status", "arrived_at"],
            rows=[
                {
                    "encounter_code": e.encounter_code,
                    "patient_code": p.patient_code,
                    "patient_name": p.full_name,
                    "department": e.department,
                    "priority": e.triage_priority.value,
                    "status": e.status.value,
                    "arrived_at": e.arrived_at.isoformat(),
                }
                for e, p in pairs
            ],
            summary={"total_cases": len(pairs)},
            generated_at=now,
        )

    if rtype == "priorities":
        stmt = select(Encounter)
        if start_dt:
            stmt = stmt.where(Encounter.arrived_at >= start_dt)
        if end_dt:
            stmt = stmt.where(Encounter.arrived_at <= end_dt)
        encs = db.execute(stmt).scalars().all()
        counts = {lvl: sum(1 for e in encs if e.triage_priority == lvl) for lvl in PriorityLevel}
        return AdminReportResponse(
            report_type="priorities",
            title="Priority-Wise Patient Report",
            columns=["priority", "label", "count", "percentage"],
            rows=[
                {
                    "priority": lvl.value,
                    "label": lbl,
                    "count": counts[lvl],
                    "percentage": round((counts[lvl] / len(encs)) * 100, 1) if encs else 0.0,
                }
                for lvl, lbl, _w in PRIORITY_META
            ],
            summary={"total_cases": len(encs)},
            generated_at=now,
        )

    if rtype in ("beds", "departments"):
        depts = list_departments_with_occupancy(db)
        return AdminReportResponse(
            report_type=rtype,
            title="Bed Occupancy Report" if rtype == "beds" else "Department Performance Report",
            columns=["code", "name", "active", "total_beds", "available_beds", "occupied_beds", "reserved_beds", "maintenance_beds", "occupancy_pct", "staff_count", "on_duty_staff"],
            rows=[
                {
                    "code": d.code,
                    "name": d.name,
                    "active": "Yes" if d.is_active else "No",
                    "total_beds": d.total_beds,
                    "available_beds": d.available_beds,
                    "occupied_beds": d.occupied_beds,
                    "reserved_beds": d.reserved_beds,
                    "maintenance_beds": d.maintenance_beds,
                    "occupancy_pct": d.occupancy_percentage,
                    "staff_count": d.staff_count,
                    "on_duty_staff": d.on_duty_staff_count,
                }
                for d in depts
            ],
            summary={"total_departments": len(depts), "total_beds": sum(d.total_beds for d in depts)},
            generated_at=now,
        )

    if rtype in ("staff_availability", "staff_approvals"):
        users = db.execute(select(User).order_by(desc(User.created_at))).scalars().all()
        return AdminReportResponse(
            report_type=rtype,
            title="Staff Availability Report" if rtype == "staff_availability" else "Staff Approval Report",
            columns=["staff_code", "full_name", "role", "department", "approval_status", "availability_status", "active", "shift_details"],
            rows=[
                {
                    "staff_code": u.staff_code or "—",
                    "full_name": u.full_name,
                    "role": ROLE_LABELS.get(u.role, u.role.value),
                    "department": u.department or "Unassigned",
                    "approval_status": u.approval_status.value,
                    "availability_status": u.availability_status.value,
                    "active": "Yes" if u.is_active else "No",
                    "shift_details": u.shift_details or "—",
                }
                for u in users
            ],
            summary={
                "total_staff": len(users),
                "pending_approvals": sum(1 for u in users if u.approval_status == StaffApprovalStatus.PENDING),
                "on_duty": sum(1 for u in users if u.availability_status in (StaffAvailabilityStatus.ON_DUTY, StaffAvailabilityStatus.AVAILABLE)),
            },
            generated_at=now,
        )

    if rtype == "equipment":
        devices = db.execute(select(EquipmentDevice).order_by(EquipmentDevice.category)).scalars().all()
        return AdminReportResponse(
            report_type="equipment",
            title="Equipment Availability Report",
            columns=["equipment_code", "name", "category", "department", "location", "status"],
            rows=[
                {
                    "equipment_code": d.equipment_code,
                    "name": d.name,
                    "category": d.category,
                    "department": d.department,
                    "location": d.location,
                    "status": d.status.value,
                }
                for d in devices
            ],
            summary={"total_devices": len(devices)},
            generated_at=now,
        )

    if rtype == "transfers":
        stmt = select(PatientTransfer).order_by(desc(PatientTransfer.requested_at))
        if start_dt:
            stmt = stmt.where(PatientTransfer.requested_at >= start_dt)
        if end_dt:
            stmt = stmt.where(PatientTransfer.requested_at <= end_dt)
        trs = db.execute(stmt).scalars().all()
        return AdminReportResponse(
            report_type="transfers",
            title="Patient Transfers Report",
            columns=["transfer_code", "direction", "from_unit", "to_unit", "priority", "status", "requested_at"],
            rows=[
                {
                    "transfer_code": t.transfer_code,
                    "direction": t.direction.value,
                    "from_unit": t.from_unit,
                    "to_unit": t.to_unit,
                    "priority": t.priority.value,
                    "status": t.status.value,
                    "requested_at": t.requested_at.isoformat(),
                }
                for t in trs
            ],
            summary={"total_transfers": len(trs)},
            generated_at=now,
        )

    raise HTTPException(status_code=400, detail=f"Unknown report type: {report_type}")


def export_admin_report_csv(report: AdminReportResponse) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=report.columns)
    writer.writeheader()
    for row in report.rows:
        writer.writerow({col: row.get(col, "") for col in report.columns})
    return buf.getvalue()


def create_transfer_request(
    db: Session,
    payload: TransferCreateRequest,
    actor: User,
) -> TransferResponse:
    code = f"TR-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
    tr = PatientTransfer(
        transfer_code=code,
        direction=payload.direction,
        from_unit=payload.from_unit.strip(),
        to_unit=payload.to_unit.strip(),
        priority=payload.priority,
        status=TransferStatus.PENDING,
        notes=(payload.notes or "").strip() or None,
        is_synthetic_seed=False,
    )
    db.add(tr)
    db.add(
        OperationalActivity(
            category="Transfer",
            summary=f"Created transfer {code} ({tr.from_unit} -> {tr.to_unit}, {tr.priority.value}).",
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=ActivityTone.INFO,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )
    db.commit()
    db.refresh(tr)
    return TransferResponse(
        id=tr.id,
        transfer_code=tr.transfer_code,
        direction=tr.direction,
        from_unit=tr.from_unit,
        to_unit=tr.to_unit,
        priority=tr.priority,
        status=tr.status,
        assigned_dispatcher_id=tr.assigned_dispatcher_id,
        assigned_dispatcher_name=None,
        notes=tr.notes,
        requested_at=tr.requested_at,
        is_synthetic=tr.is_synthetic_seed,
    )


def update_transfer_request(
    db: Session,
    transfer_id: Any,
    payload: TransferUpdateRequest,
    actor: User,
) -> TransferResponse:
    tr = db.execute(select(PatientTransfer).where(PatientTransfer.id == transfer_id)).scalar_one_or_none()
    if tr is None:
        raise HTTPException(status_code=404, detail="Transfer request not found.")
    data = payload.model_dump(exclude_unset=True)
    changes: list[str] = []
    if "status" in data and data["status"] is not None:
        changes.append(f"status {tr.status.value}->{data['status'].value}")
        tr.status = data["status"]
    dispatcher_name: str | None = None
    if "assigned_dispatcher_id" in data:
        disp_id = data["assigned_dispatcher_id"]
        if disp_id is not None:
            disp = db.execute(select(User).where(User.id == disp_id)).scalar_one_or_none()
            if disp is None:
                raise HTTPException(status_code=404, detail="Assigned dispatcher not found.")
            dispatcher_name = disp.full_name
            changes.append(f"dispatcher={disp.full_name}")
        tr.assigned_dispatcher_id = disp_id
    if "notes" in data:
        tr.notes = (data["notes"] or "").strip() or None
    db.add(
        OperationalActivity(
            category="Transfer",
            summary=f"Updated transfer {tr.transfer_code}: {', '.join(changes) or 'details updated'}."[:300],
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=ActivityTone.SUCCESS if tr.status == TransferStatus.COMPLETED else ActivityTone.INFO,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )
    db.commit()
    db.refresh(tr)
    if tr.assigned_dispatcher_id and dispatcher_name is None:
        disp = db.execute(select(User).where(User.id == tr.assigned_dispatcher_id)).scalar_one_or_none()
        dispatcher_name = disp.full_name if disp else None
    return TransferResponse(
        id=tr.id,
        transfer_code=tr.transfer_code,
        direction=tr.direction,
        from_unit=tr.from_unit,
        to_unit=tr.to_unit,
        priority=tr.priority,
        status=tr.status,
        assigned_dispatcher_id=tr.assigned_dispatcher_id,
        assigned_dispatcher_name=dispatcher_name,
        notes=tr.notes,
        requested_at=tr.requested_at,
        is_synthetic=tr.is_synthetic_seed,
    )
