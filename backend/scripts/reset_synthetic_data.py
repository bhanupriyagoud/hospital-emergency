"""Deterministic synthetic data reset command for development & assessment testing.

Safety guarantees:
- Refuses to execute when APP_ENV is 'production' or 'prod'.
- Requires explicit `--confirm` flag to modify the database (`--dry-run` previews only).
- Removes ONLY rows tagged `is_synthetic_seed = True` (plus child rows linked solely to
  synthetic encounters/bundles).
- Never deletes genuine hospital records, `users`, or `auth_sessions`.
- Re-seeds deterministic synthetic fixtures idempotently via `seed_synthetic_data.seed_all()`.

Usage (from backend/):
    # Preview what would be reset without deleting anything:
    .\\.venv\\Scripts\\python.exe scripts\\reset_synthetic_data.py --dry-run

    # Safely reset synthetic data and re-seed deterministically:
    .\\.venv\\Scripts\\python.exe scripts\\reset_synthetic_data.py --confirm
"""

import argparse
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
if str(BACKEND_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT / "scripts"))

from sqlalchemy import delete, func, select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Bed,
    BedAllocationHistory,
    BedWaitingListEntry,
    Department,
    EmergencyCase,
    Encounter,
    EquipmentDevice,
    EquipmentItem,
    OperationalActivity,
    OutboxEvent,
    Patient,
    PatientTransfer,
    ResourceBundle,
    ResourceBundleItem,
    StaffGroup,
)
from cleanup_synthetic_data import run_cleanup  # noqa: E402
from seed_synthetic_data import seed_all  # noqa: E402


def _assert_safe_environment() -> None:
    env = get_settings().app_env.strip().lower()
    if env in ("production", "prod"):
        raise RuntimeError(
            f"REFUSING to reset synthetic data while APP_ENV='{env}'. "
            "This command is strictly for development and assessment testing."
        )


def _cleanup_synthetic_dependents() -> None:
    """Clean synthetic beds, devices, bundles, and waiting rows before core cleanup."""
    with SessionLocal() as db:
        syn_enc_ids = list(
            db.scalars(select(Encounter.id).where(Encounter.is_synthetic_seed.is_(True))).all()
        )
        syn_bundle_ids = (
            list(
                db.scalars(
                    select(ResourceBundle.id).where(ResourceBundle.encounter_id.in_(syn_enc_ids))
                ).all()
            )
            if syn_enc_ids
            else []
        )
        if syn_bundle_ids:
            db.execute(
                delete(ResourceBundleItem).where(ResourceBundleItem.bundle_id.in_(syn_bundle_ids))
            )
            db.execute(
                delete(PatientTransfer).where(
                    PatientTransfer.source_bundle_id.in_(syn_bundle_ids)
                    | PatientTransfer.destination_bundle_id.in_(syn_bundle_ids)
                )
            )
            db.execute(delete(ResourceBundle).where(ResourceBundle.id.in_(syn_bundle_ids)))
        if syn_enc_ids:
            db.execute(
                delete(BedAllocationHistory).where(
                    BedAllocationHistory.encounter_id.in_(syn_enc_ids)
                )
            )
            db.execute(
                delete(BedWaitingListEntry).where(
                    BedWaitingListEntry.encounter_id.in_(syn_enc_ids)
                )
            )
            db.execute(
                delete(OutboxEvent).where(
                    OutboxEvent.aggregate_id.in_([str(i) for i in syn_enc_ids])
                )
            )

        syn_beds_removed = db.execute(
            delete(Bed).where(
                Bed.is_synthetic_seed.is_(True), Bed.current_encounter_id.is_(None)
            )
        ).rowcount
        syn_eq_removed = db.execute(
            delete(EquipmentDevice).where(EquipmentDevice.is_synthetic_seed.is_(True))
        ).rowcount
        db.commit()
        print(f"  synthetic_bundles: {len(syn_bundle_ids)} removed")
        print(f"  synthetic_beds: {syn_beds_removed or 0} removed")
        print(f"  synthetic_equipment_devices: {syn_eq_removed or 0} removed")


def _print_counts(label: str) -> None:
    with SessionLocal() as db:
        print(f"{label}:")
        for name, model in [
            ("departments (synthetic)", Department),
            ("emergency_cases (synthetic)", EmergencyCase),
            ("equipment_items (synthetic)", EquipmentItem),
            ("staff_groups (synthetic)", StaffGroup),
            ("patient_transfers (synthetic)", PatientTransfer),
            ("operational_activity (synthetic)", OperationalActivity),
            ("patients (real)", Patient),
            ("encounters (real)", Encounter),
        ]:
            is_real = "(real)" in name
            col = model.is_synthetic_seed
            cnt = db.scalar(
                select(func.count()).select_from(model).where(col.is_(not is_real))
            )
            print(f"  {name}: {cnt}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Deterministically reset ONLY synthetic test data (preserves real hospital records)."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview synthetic rows eligible for reset without modifying PostgreSQL.",
    )
    mode.add_argument(
        "--confirm",
        action="store_true",
        help="Clean synthetic rows and re-seed deterministic assessment data.",
    )
    args = parser.parse_args()

    _assert_safe_environment()

    if args.dry_run:
        run_cleanup(dry_run=True)
        _print_counts("Current database snapshot")
        return

    print("=== Deterministic Synthetic Reset (Real Records Protected) ===")
    _cleanup_synthetic_dependents()
    run_cleanup(dry_run=False)
    seed_all()
    _print_counts("Post-reset database snapshot")


if __name__ == "__main__":
    main()
