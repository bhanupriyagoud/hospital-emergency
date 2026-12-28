"""Safe cleanup script that removes ONLY synthetic seed records.

Guarantees:
- Never deletes `users` (including `demo_coordinator`) or `auth_sessions`.
- Never deletes any record where `is_synthetic_seed = False`.
- Respects foreign-key referential integrity by deleting child tables first
  and skipping any synthetic parent still referenced by a real record.

Usage (from backend/):
    # Preview counts without deleting anything:
    .\\.venv\\Scripts\\python.exe scripts\\cleanup_synthetic_data.py --dry-run

    # Actually delete synthetic seed rows inside a single transaction:
    .\\.venv\\Scripts\\python.exe scripts\\cleanup_synthetic_data.py --confirm
"""

import argparse
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import delete, select  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.operations import (  # noqa: E402
    Department,
    EmergencyCase,
    EquipmentItem,
    OperationalActivity,
    PatientTransfer,
    StaffGroup,
)
from app.models.patient import Encounter, Patient  # noqa: E402


def run_cleanup(*, dry_run: bool) -> None:
    db = SessionLocal()
    try:
        real_patient_ids = select(Encounter.patient_id).where(
            Encounter.is_synthetic_seed.is_(False)
        )
        real_case_ids = select(PatientTransfer.case_id).where(
            PatientTransfer.case_id.is_not(None),
            PatientTransfer.is_synthetic_seed.is_(False),
        )
        real_dept_ids_from_encounters = select(Encounter.department_id).where(
            Encounter.department_id.is_not(None),
            Encounter.is_synthetic_seed.is_(False),
        )
        real_dept_ids_from_cases = select(EmergencyCase.department_id).where(
            EmergencyCase.department_id.is_not(None),
            EmergencyCase.is_synthetic_seed.is_(False),
        )

        statements = [
            (
                "operational_activity",
                delete(OperationalActivity).where(
                    OperationalActivity.is_synthetic_seed.is_(True)
                ),
                select(OperationalActivity.id).where(
                    OperationalActivity.is_synthetic_seed.is_(True)
                ),
            ),
            (
                "patient_transfers",
                delete(PatientTransfer).where(
                    PatientTransfer.is_synthetic_seed.is_(True)
                ),
                select(PatientTransfer.id).where(
                    PatientTransfer.is_synthetic_seed.is_(True)
                ),
            ),
            (
                "encounters",
                delete(Encounter).where(Encounter.is_synthetic_seed.is_(True)),
                select(Encounter.id).where(Encounter.is_synthetic_seed.is_(True)),
            ),
            (
                "patients",
                delete(Patient).where(
                    Patient.is_synthetic_seed.is_(True),
                    Patient.id.not_in(real_patient_ids),
                ),
                select(Patient.id).where(
                    Patient.is_synthetic_seed.is_(True),
                    Patient.id.not_in(real_patient_ids),
                ),
            ),
            (
                "emergency_cases",
                delete(EmergencyCase).where(
                    EmergencyCase.is_synthetic_seed.is_(True),
                    EmergencyCase.id.not_in(real_case_ids),
                ),
                select(EmergencyCase.id).where(
                    EmergencyCase.is_synthetic_seed.is_(True),
                    EmergencyCase.id.not_in(real_case_ids),
                ),
            ),
            (
                "departments",
                delete(Department).where(
                    Department.is_synthetic_seed.is_(True),
                    Department.id.not_in(real_dept_ids_from_encounters),
                    Department.id.not_in(real_dept_ids_from_cases),
                ),
                select(Department.id).where(
                    Department.is_synthetic_seed.is_(True),
                    Department.id.not_in(real_dept_ids_from_encounters),
                    Department.id.not_in(real_dept_ids_from_cases),
                ),
            ),
            (
                "equipment_items",
                delete(EquipmentItem).where(EquipmentItem.is_synthetic_seed.is_(True)),
                select(EquipmentItem.id).where(EquipmentItem.is_synthetic_seed.is_(True)),
            ),
            (
                "staff_groups",
                delete(StaffGroup).where(StaffGroup.is_synthetic_seed.is_(True)),
                select(StaffGroup.id).where(StaffGroup.is_synthetic_seed.is_(True)),
            ),
        ]

        if dry_run:
            print("DRY RUN — no records will be deleted:")
            for table_name, _del_stmt, count_stmt in statements:
                count = len(db.execute(count_stmt).all())
                print(f"  {table_name}: {count} synthetic row(s) would be removed")
            print("Protected tables untouched: users, auth_sessions")
            return

        print("Removing synthetic seed records (users & real records preserved):")
        for table_name, del_stmt, _count_stmt in statements:
            result = db.execute(del_stmt)
            print(f"  {table_name}: {result.rowcount or 0} removed")
        db.commit()
        print("Cleanup completed safely.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Safely remove only synthetic seed records from PostgreSQL."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Show synthetic rows eligible for deletion without deleting anything.",
    )
    mode.add_argument(
        "--confirm",
        action="store_true",
        help="Execute deletion of synthetic seed rows inside a transaction.",
    )
    args = parser.parse_args()
    run_cleanup(dry_run=bool(args.dry_run))


if __name__ == "__main__":
    main()
