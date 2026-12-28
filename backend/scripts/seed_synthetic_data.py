"""Deterministic synthetic seed script for development and assessment testing.

IMPORTANT:
- Kept intentionally outside `backend/app/` and never invoked automatically.
- Tags every inserted row with `is_synthetic_seed=True`.
- Idempotent: existing rows matched by unique code/name are left untouched.

Usage (from backend/ after running `alembic upgrade head`):
    .\\.venv\\Scripts\\python.exe scripts\\seed_synthetic_data.py
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.enums import (  # noqa: E402
    ActivityTone,
    CaseStatus,
    PriorityLevel,
    TransferDirection,
    TransferStatus,
)
from app.models.operations import (  # noqa: E402
    Department,
    EmergencyCase,
    EquipmentItem,
    OperationalActivity,
    PatientTransfer,
    StaffGroup,
)

# Fixed anchor offset so repeated runs stay deterministic relative to run time.
SEED_TIME = datetime(2026, 12, 21, 10, 0, 0, tzinfo=timezone.utc)


def seed_all() -> None:
    db = SessionLocal()
    try:
        # 1. Departments
        dept_specs = [
            ("ED", "Emergency Dept (ED)", 34, 29),
            ("ICU", "Intensive Care (ICU)", 24, 22),
            ("TRM", "Trauma Unit", 16, 12),
            ("CCU", "Cardiac Care (CCU)", 16, 11),
            ("PED", "Pediatric Emergency", 14, 8),
            ("OBS", "General Acute Observation", 16, 10),
        ]
        dept_map: dict[str, Department] = {}
        for code, name, total, occupied in dept_specs:
            existing = db.execute(
                select(Department).where(Department.code == code)
            ).scalar_one_or_none()
            if existing is None:
                existing = Department(
                    code=code,
                    name=name,
                    total_beds=total,
                    occupied_beds=occupied,
                    is_synthetic_seed=True,
                )
                db.add(existing)
                db.flush()
            dept_map[code] = existing

        # 2. Equipment
        equip_specs = [
            ("Mechanical Ventilators", "Respiratory", 9, 25, 2),
            ("Multiparameter Monitors", "Monitoring", 16, 48, 2),
            ("Defibrillators (AED / ALS)", "Resuscitation", 8, 11, 1),
            ("IV Infusion Pumps", "Therapy", 21, 52, 3),
            ("Portable X-Ray Units", "Imaging", 3, 4, 1),
            ("Transport Stretchers", "Mobility", 14, 26, 2),
        ]
        for name, category, avail, in_use, maint in equip_specs:
            if (
                db.execute(
                    select(EquipmentItem.id).where(EquipmentItem.name == name)
                ).first()
                is None
            ):
                db.add(
                    EquipmentItem(
                        name=name,
                        category=category,
                        available_count=avail,
                        in_use_count=in_use,
                        maintenance_count=maint,
                        is_synthetic_seed=True,
                    )
                )

        # 3. Staff groups
        staff_specs = [
            ("Emergency Physicians", "ED / Trauma", 11, 14, 2),
            ("Triage Nurses", "Intake Bays", 8, 10, 1),
            ("ICU Critical Nurses", "ICU / CCU", 18, 22, 2),
            ("Paramedics & Dispatch", "Ambulance Bay", 9, 12, 0),
            ("Respiratory Therapists", "Critical Care", 6, 8, 1),
        ]
        for role_name, unit, on_duty, total, on_break in staff_specs:
            if (
                db.execute(
                    select(StaffGroup.id).where(StaffGroup.role_name == role_name)
                ).first()
                is None
            ):
                db.add(
                    StaffGroup(
                        role_name=role_name,
                        unit=unit,
                        on_duty_count=on_duty,
                        total_count=total,
                        on_break_count=on_break,
                        is_synthetic_seed=True,
                    )
                )

        # 4. Synthetic anonymized emergency cases
        now = datetime.now(timezone.utc)
        case_specs = [
            ("SYN-2041", PriorityLevel.P1, "Acute respiratory distress", "Resus Bay 1", "ED", CaseStatus.IN_TREATMENT, "Attending Team A", 12),
            ("SYN-2044", PriorityLevel.P1, "Suspected STEMI / chest pain", "Resus Bay 3", "CCU", CaseStatus.INCOMING_EMS, "Cardiac On-Call", 4),
            ("SYN-2039", PriorityLevel.P2, "Severe blunt extremity trauma", "Trauma Bay 2", "TRM", CaseStatus.AWAITING_BED, "Trauma Resident", 18),
            ("SYN-2042", PriorityLevel.P2, "Focal neurological deficit", "CT Pathway", "ICU", CaseStatus.IN_TREATMENT, "Stroke Nurse Lead", 15),
            ("SYN-2036", PriorityLevel.P3, "Persistent high fever & dehydration", "Acute Pod B", "ED", CaseStatus.TRIAGED, "Triage Station 2", 26),
            ("SYN-2038", PriorityLevel.P3, "Moderate abdominal pain", "Acute Pod A", "OBS", CaseStatus.AWAITING_BED, "ED Charge Nurse", 22),
            ("SYN-2031", PriorityLevel.P4, "Minor wrist laceration", "Fast Track 1", "ED", CaseStatus.TRIAGED, "Fast Track NP", 39),
        ]
        for code, priority, complaint, zone, dept_code, status_val, role, mins_ago in case_specs:
            if (
                db.execute(
                    select(EmergencyCase.id).where(EmergencyCase.case_code == code)
                ).first()
                is None
            ):
                db.add(
                    EmergencyCase(
                        case_code=code,
                        priority=priority,
                        complaint=complaint,
                        zone=zone,
                        department_id=dept_map[dept_code].id,
                        status=status_val,
                        assigned_role=role,
                        arrived_at=now - timedelta(minutes=mins_ago),
                        is_synthetic_seed=True,
                    )
                )

        # 5. Synthetic patient transfers
        transfer_specs = [
            ("SYN-TR-101", TransferDirection.INCOMING, "Regional Clinic North", "Emergency Dept (ED)", PriorityLevel.P1, TransferStatus.PENDING),
            ("SYN-TR-102", TransferDirection.OUTGOING, "Trauma Unit", "Step-Down Ward B", PriorityLevel.P2, TransferStatus.PENDING),
            ("SYN-TR-103", TransferDirection.INCOMING, "EMS Field Unit 4", "Cardiac Care (CCU)", PriorityLevel.P2, TransferStatus.PENDING),
            ("SYN-TR-104", TransferDirection.OUTGOING, "Emergency Dept (ED)", "General Acute Observation", PriorityLevel.P3, TransferStatus.PENDING),
        ]
        for code, direction, from_unit, to_unit, priority, status_val in transfer_specs:
            if (
                db.execute(
                    select(PatientTransfer.id).where(
                        PatientTransfer.transfer_code == code
                    )
                ).first()
                is None
            ):
                db.add(
                    PatientTransfer(
                        transfer_code=code,
                        direction=direction,
                        from_unit=from_unit,
                        to_unit=to_unit,
                        priority=priority,
                        status=status_val,
                        is_synthetic_seed=True,
                        requested_at=SEED_TIME,
                    )
                )

        # 6. Synthetic operational activity (only add if table currently has no synthetic entries)
        has_seed_activity = (
            db.execute(
                select(OperationalActivity.id).where(
                    OperationalActivity.is_synthetic_seed.is_(True)
                )
            ).first()
            is not None
        )
        if not has_seed_activity:
            activity_specs = [
                ("Case", "Synthetic case SYN-2044 flagged P1 incoming via EMS.", "Dispatch Console", ActivityTone.CRITICAL, 2),
                ("Bed", "ICU synthetic seed occupancy initialized at 22/24 beds.", "Bed Coordinator", ActivityTone.WARNING, 8),
                ("Equipment", "2 mechanical ventilators marked ready after check (seed).", "Biomed Support", ActivityTone.SUCCESS, 15),
                ("Transfer", "Outgoing synthetic transfer SYN-TR-102 queued.", "Transfer Desk", ActivityTone.INFO, 23),
            ]
            for cat, summary, actor, tone, mins_ago in activity_specs:
                db.add(
                    OperationalActivity(
                        category=cat,
                        summary=summary,
                        actor_role=actor,
                        tone=tone,
                        is_synthetic_seed=True,
                        created_at=now - timedelta(minutes=mins_ago),
                    )
                )

        db.commit()
        print("Deterministic synthetic seed data applied cleanly.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_all()
