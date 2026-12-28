"""Controlled, authorized read-only SQLAlchemy tools for the AI Assistant.

Security invariants:
- No arbitrary SQL execution.
- Every tool checks the authenticated user's role authorization.
- Optional department restriction parameter enforces department-level scoping.
- Never modifies patient or operational records.
- Never logs patient names, phone numbers, addresses, or secrets.
"""

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.enums import (
    ActivityTone,
    CaseStatus,
    HospitalRole,
    PriorityLevel,
    TransferDirection,
    TransferStatus,
)
from app.models.operations import (
    Department,
    OperationalActivity,
    PatientTransfer,
)
from app.models.patient import Encounter, Patient
from app.models.user import User
from app.services.auth import ROLE_LABELS
from app.services.dashboard import PRIORITY_META, list_bed_occupancy, list_equipment, list_staff
from app.services.patient import ACTIVE_ENCOUNTER_STATUSES, ENCOUNTER_STATUS_LABELS, _compute_wait_minutes
from app.services.search import search_records

ALL_STAFF_ROLES: frozenset[HospitalRole] = frozenset(
    {
        HospitalRole.EMERGENCY_COORDINATOR,
        HospitalRole.PHYSICIAN,
        HospitalRole.TRIAGE_NURSE,
        HospitalRole.AMBULANCE_DISPATCHER,
        HospitalRole.SUPPLY_MANAGER,
        HospitalRole.ADMINISTRATOR,
    }
)

CLINICAL_PATIENT_ROLES: frozenset[HospitalRole] = frozenset(
    {
        HospitalRole.EMERGENCY_COORDINATOR,
        HospitalRole.PHYSICIAN,
        HospitalRole.TRIAGE_NURSE,
        HospitalRole.AMBULANCE_DISPATCHER,
        HospitalRole.ADMINISTRATOR,
    }
)


def _check_access(
    user: User,
    allowed_roles: frozenset[HospitalRole],
    *,
    department_scope: str | None = None,
    requested_department: str | None = None,
) -> None:
    if not user.is_active or user.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your role is not authorized to access this operational data.",
        )
    if (
        department_scope
        and requested_department
        and department_scope.strip().lower() != requested_department.strip().lower()
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied for the requested department.",
        )


def log_assistant_audit(db: Session, user: User, tools_used: list[str]) -> None:
    """Record a non-PII operational audit entry when the assistant runs DB tools."""
    if not tools_used:
        return
    try:
        db.add(
            OperationalActivity(
                category="Assistant",
                summary=f"AI assistant executed read-only tools: {', '.join(tools_used)}.",
                actor_role=ROLE_LABELS.get(user.role, user.role.value),
                tone=ActivityTone.INFO,
                actor_user_id=user.id,
                is_synthetic_seed=False,
            )
        )
        db.commit()
    except Exception:
        db.rollback()


def tool_search_patients(
    db: Session,
    user: User,
    *,
    query: str,
    department_scope: str | None = None,
    limit: int = 8,
) -> dict[str, Any]:
    """Tool 1: Controlled patient/encounter/case lookup."""
    _check_access(user, CLINICAL_PATIENT_ROLES)
    response = search_records(db, query=query, limit=limit)

    matches = response.results
    if department_scope:
        scope_lower = department_scope.strip().lower()
        matches = [
            item
            for item in matches
            if item.type != "encounter"
            or scope_lower in item.department_or_zone.lower()
        ]

    safe_records = [
        {
            "type": item.type,
            "code": item.primary_code,
            "patient_code": item.secondary_code or item.primary_code,
            "name": item.title,
            "department": item.department_or_zone,
            "priority": item.priority.value if item.priority else None,
            "status": item.status,
            "timestamp": item.timestamp.isoformat(),
        }
        for item in matches
    ]
    return {"query": query, "count": len(safe_records), "matches": safe_records}


def tool_get_encounter_counts(
    db: Session,
    user: User,
    *,
    priorities: list[PriorityLevel] | None = None,
    department_scope: str | None = None,
) -> dict[str, Any]:
    """Tool 2: Emergency encounter counts and optional P1/P2 listing."""
    _check_access(user, ALL_STAFF_ROLES)
    stmt = (
        select(Encounter)
        .join(Patient, Encounter.patient_id == Patient.id)
        .options(joinedload(Encounter.patient))
    )
    if department_scope:
        stmt = stmt.where(
            func.lower(Encounter.department) == department_scope.strip().lower()
        )
    all_rows = db.execute(stmt).scalars().unique().all()
    active_rows = [r for r in all_rows if r.status in ACTIVE_ENCOUNTER_STATUSES]

    filtered_rows = active_rows
    if priorities:
        priority_set = set(priorities)
        filtered_rows = [r for r in active_rows if r.triage_priority in priority_set]

    now = datetime.now(timezone.utc)
    records = []
    if user.role in CLINICAL_PATIENT_ROLES:
        records = [
            {
                "type": "encounter",
                "code": row.encounter_code,
                "patient_code": row.patient.patient_code,
                "name": row.patient.full_name,
                "department": row.department,
                "priority": row.triage_priority.value,
                "status": ENCOUNTER_STATUS_LABELS.get(row.status, row.status.value),
                "wait_minutes": _compute_wait_minutes(row.arrived_at, now),
            }
            for row in sorted(filtered_rows, key=lambda r: (r.triage_priority.value, r.arrived_at))[:10]
        ]

    return {
        "total_encounters": len(all_rows),
        "active_encounters": len(active_rows),
        "matched_priority_count": len(filtered_rows),
        "records": records,
    }


def tool_get_waiting_cases(
    db: Session,
    user: User,
    *,
    department_scope: str | None = None,
) -> dict[str, Any]:
    """Tool 3: Waiting case counts (TRIAGED / AWAITING_BED) and average wait."""
    _check_access(user, ALL_STAFF_ROLES)
    waiting_statuses = (CaseStatus.TRIAGED, CaseStatus.AWAITING_BED)
    stmt = (
        select(Encounter)
        .join(Patient, Encounter.patient_id == Patient.id)
        .options(joinedload(Encounter.patient))
        .where(Encounter.status.in_(waiting_statuses))
    )
    if department_scope:
        stmt = stmt.where(
            func.lower(Encounter.department) == department_scope.strip().lower()
        )
    rows = db.execute(stmt).scalars().unique().all()
    now = datetime.now(timezone.utc)
    waits = [_compute_wait_minutes(row.arrived_at, now) for row in rows]
    avg_wait = round(sum(waits) / len(waits)) if waits else None

    by_priority: dict[str, int] = {lvl.value: 0 for lvl in PriorityLevel}
    for row in rows:
        by_priority[row.triage_priority.value] += 1

    records = []
    if user.role in CLINICAL_PATIENT_ROLES:
        records = [
            {
                "type": "encounter",
                "code": row.encounter_code,
                "patient_code": row.patient.patient_code,
                "name": row.patient.full_name,
                "department": row.department,
                "priority": row.triage_priority.value,
                "status": ENCOUNTER_STATUS_LABELS.get(row.status, row.status.value),
                "wait_minutes": _compute_wait_minutes(row.arrived_at, now),
            }
            for row in sorted(rows, key=lambda r: (r.triage_priority.value, r.arrived_at))[:8]
        ]

    return {
        "waiting_count": len(rows),
        "avg_wait_minutes": avg_wait,
        "by_priority": by_priority,
        "records": records,
    }


def tool_get_priority_distribution(
    db: Session,
    user: User,
    *,
    department_scope: str | None = None,
) -> dict[str, Any]:
    """Tool 4: Active triage priority distribution (P1-P4)."""
    _check_access(user, ALL_STAFF_ROLES)
    stmt = select(Encounter).where(Encounter.status.in_(ACTIVE_ENCOUNTER_STATUSES))
    if department_scope:
        stmt = stmt.where(
            func.lower(Encounter.department) == department_scope.strip().lower()
        )
    rows = db.execute(stmt).scalars().all()
    total = len(rows)
    counts: dict[PriorityLevel, int] = {lvl: 0 for lvl in PriorityLevel}
    for row in rows:
        counts[row.triage_priority] += 1

    tiers = [
        {
            "level": lvl.value,
            "label": label,
            "count": counts[lvl],
            "percentage": round((counts[lvl] / total) * 100) if total > 0 else 0,
        }
        for lvl, label, _target in PRIORITY_META
    ]
    return {"total_active": total, "distribution": tiers}


def tool_get_bed_availability(
    db: Session,
    user: User,
    *,
    department_filter: str | None = None,
    department_scope: str | None = None,
) -> dict[str, Any]:
    """Tool 5: Department bed occupancy and open beds."""
    _check_access(
        user,
        ALL_STAFF_ROLES,
        department_scope=department_scope,
        requested_department=department_filter,
    )
    all_depts = list_bed_occupancy(db)
    if department_scope:
        all_depts = [
            d for d in all_depts if department_scope.strip().lower() in d.department.lower()
        ]
    if department_filter:
        key = department_filter.strip().lower()
        all_depts = [
            d for d in all_depts if key in d.department.lower() or key == d.code.lower()
        ]

    departments_data = [
        {
            "code": d.code,
            "department": d.department,
            "occupied": d.occupied,
            "total": d.total,
            "available": d.available,
            "occupancy_pct": round((d.occupied / d.total) * 100, 1) if d.total > 0 else 0.0,
            "status": d.status,
        }
        for d in all_depts
    ]

    total_beds = sum(d["total"] for d in departments_data)
    available_beds = sum(d["available"] for d in departments_data)
    most_available = max(departments_data, key=lambda d: d["available"], default=None)
    highest_occ = max(departments_data, key=lambda d: d["occupancy_pct"], default=None)

    return {
        "department_count": len(departments_data),
        "total_beds": total_beds,
        "available_beds": available_beds,
        "departments": departments_data,
        "most_available_department": most_available,
        "highest_occupancy_department": highest_occ,
    }


def tool_get_equipment_availability(db: Session, user: User) -> dict[str, Any]:
    """Tool 6: Equipment readiness, usage, maintenance, and low-reserve flags."""
    _check_access(user, ALL_STAFF_ROLES)
    items = list_equipment(db)
    data = []
    shortages = []
    for item in items:
        ratio = item.available / item.total if item.total > 0 else 0
        is_low = item.total > 0 and (item.available <= 2 or ratio <= 0.2)
        entry = {
            "name": item.name,
            "category": item.category,
            "available": item.available,
            "in_use": item.in_use,
            "maintenance": item.maintenance,
            "total": item.total,
            "low_reserve": is_low,
        }
        data.append(entry)
        if is_low:
            shortages.append(entry)

    return {
        "item_count": len(data),
        "total_available": sum(d["available"] for d in data),
        "shortage_count": len(shortages),
        "shortages": shortages,
        "items": data,
    }


def tool_get_staff_availability(db: Session, user: User) -> dict[str, Any]:
    """Tool 7: On-duty staff counts by role group and unit."""
    _check_access(user, ALL_STAFF_ROLES)
    groups = list_staff(db)
    data = [
        {
            "role": g.role,
            "unit": g.unit,
            "on_duty": g.on_duty,
            "total": g.total,
            "on_break": g.on_break,
        }
        for g in groups
    ]
    return {
        "group_count": len(data),
        "total_on_duty": sum(d["on_duty"] for d in data),
        "total_roster": sum(d["total"] for d in data),
        "groups": data,
    }


def tool_get_pending_transfers(
    db: Session,
    user: User,
    *,
    department_scope: str | None = None,
) -> dict[str, Any]:
    """Tool 8: Pending patient transfer requests and direction breakdown."""
    _check_access(user, ALL_STAFF_ROLES)
    rows = (
        db.execute(
            select(PatientTransfer)
            .where(PatientTransfer.status == TransferStatus.PENDING)
            .order_by(PatientTransfer.priority, PatientTransfer.requested_at)
        )
        .scalars()
        .all()
    )
    if department_scope:
        key = department_scope.strip().lower()
        rows = [
            r for r in rows if key in r.from_unit.lower() or key in r.to_unit.lower()
        ]

    incoming = sum(1 for r in rows if r.direction == TransferDirection.INCOMING)
    outgoing = sum(1 for r in rows if r.direction == TransferDirection.OUTGOING)
    transfers = [
        {
            "code": r.transfer_code,
            "direction": r.direction.value,
            "from_unit": r.from_unit,
            "to_unit": r.to_unit,
            "priority": r.priority.value,
            "status": r.status.value,
        }
        for r in rows[:10]
    ]
    return {
        "pending_count": len(rows),
        "incoming_count": incoming,
        "outgoing_count": outgoing,
        "transfers": transfers,
    }
