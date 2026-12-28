"""MED-04 Mandatory Live PostgreSQL Concurrency Test: 20 simultaneous requests for 1 bundle.

Creates ONE complete resource bundle in a dedicated isolated department (`PGM4_UNIT_<hex>`):
  - 1 Available Bed
  - 1 Available Ventilator (unique test category `PGM4_VENT_<hex>`)
  - 1 Qualified On-Duty Triage Nurse
And 20 distinct Encounters.

Fires 20 simultaneous HTTP POST /api/v1/resource-bundles/hold requests across 20 threads
and independent PostgreSQL sessions synchronized by a Barrier(20).

Asserts:
  - EXACTLY 1 returns HTTP 201 (HELD)
  - EXACTLY 19 return HTTP 409 (Conflict)
  - EXACTLY 3 active ResourceBundleItem rows exist (1 bed, 1 equipment, 1 staff)
  - Zero duplicate reservations, zero partial reservations
All `PGM4_*` records are deleted cleanly in tearDown (zero impact on real hospital data).
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import threading
import unittest
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app
from app.models import (
    Bed,
    BedWaitingListEntry,
    Department,
    Encounter,
    EquipmentDevice,
    OperationalActivity,
    OutboxEvent,
    Patient,
    ResourceBundle,
    ResourceBundleItem,
    User,
)
from app.models.enums import (
    BedStatus,
    CaseStatus,
    EquipmentStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    ResourceHoldStatus,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)


class Med04Postgres20ClientConcurrencyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db_available = False
        self.tag = uuid.uuid4().hex[:6].upper()
        self.dept_name = f"PGM4_UNIT_{self.tag}"
        self.eq_cat = f"PGM4_VENT_{self.tag}"
        self.admin_id: uuid.UUID | None = None
        self.nurse_id: uuid.UUID | None = None
        self.dept_id: uuid.UUID | None = None
        self.bed_id: uuid.UUID | None = None
        self.eq_id: uuid.UUID | None = None
        self.patient_ids: list[uuid.UUID] = []
        self.encounter_ids: list[uuid.UUID] = []
        self.admin_email = f"pgm4.admin.{self.tag.lower()}@hospital.local"

        try:
            with SessionLocal() as db:
                db.execute(select(1))
                self.db_available = True

                admin = User(
                    staff_code=f"PGM4-ADM-{self.tag}",
                    username=f"pgm4_adm_{self.tag.lower()}",
                    email=self.admin_email,
                    full_name="PGM4 Admin",
                    role=HospitalRole.ADMINISTRATOR,
                    department="Administration",
                    approval_status=StaffApprovalStatus.APPROVED,
                    availability_status=StaffAvailabilityStatus.ON_DUTY,
                    password_hash=hash_password("StrongPass!123"),
                    is_active=True,
                )
                nurse = User(
                    staff_code=f"PGM4-NRS-{self.tag}",
                    username=f"pgm4_nrs_{self.tag.lower()}",
                    email=f"pgm4.nrs.{self.tag.lower()}@hospital.local",
                    full_name="PGM4 Qualified Nurse",
                    role=HospitalRole.TRIAGE_NURSE,
                    department=self.dept_name,
                    approval_status=StaffApprovalStatus.APPROVED,
                    availability_status=StaffAvailabilityStatus.ON_DUTY,
                    password_hash=hash_password("StrongPass!123"),
                    is_active=True,
                )
                dept = Department(
                    code=f"M4{self.tag}",
                    name=self.dept_name,
                    total_beds=1,
                    occupied_beds=0,
                    is_synthetic_seed=True,
                )
                db.add_all([admin, nurse, dept])
                db.flush()

                bed = Bed(
                    bed_code=f"PGM4-B-{self.tag}",
                    department=self.dept_name,
                    department_id=dept.id,
                    bed_category="Critical Care",
                    bed_type="ICU",
                    floor_or_ward="Test",
                    status=BedStatus.AVAILABLE,
                    is_synthetic_seed=True,
                )
                vent = EquipmentDevice(
                    equipment_code=f"PGM4-V-{self.tag}",
                    name="PGM4 Ventilator",
                    category=self.eq_cat,
                    equipment_type="Ventilator",
                    department=self.dept_name,
                    location="Test Bay",
                    status=EquipmentStatus.AVAILABLE,
                    is_synthetic_seed=True,
                )
                db.add_all([bed, vent])
                db.flush()

                now = datetime.now(timezone.utc)
                for idx in range(20):
                    p = Patient(
                        patient_code=f"PGM4-P-{self.tag}-{idx:02d}",
                        full_name=f"PGM4 Patient {idx:02d}",
                        age=40,
                        gender=Gender.OTHER,
                        contact_number="9876543210",
                        address="PGM4 Test Lane",
                        registered_at=now,
                        is_synthetic_seed=True,
                    )
                    db.add(p)
                    db.flush()
                    e = Encounter(
                        encounter_code=f"PGM4-E-{self.tag}-{idx:02d}",
                        patient_id=p.id,
                        department=self.dept_name,
                        department_id=dept.id,
                        arrived_at=now,
                        status=CaseStatus.TRIAGED,
                        triage_priority=PriorityLevel.P1,
                        version=1,
                        is_synthetic_seed=True,
                    )
                    db.add(e)
                    db.flush()
                    self.patient_ids.append(p.id)
                    self.encounter_ids.append(e.id)

                db.commit()
                self.admin_id = admin.id
                self.nurse_id = nurse.id
                self.dept_id = dept.id
                self.bed_id = bed.id
                self.eq_id = vent.id
        except Exception as exc:
            self.skipTest(f"Live PostgreSQL not reachable: {exc}")

    def tearDown(self) -> None:
        if not self.db_available:
            return
        with SessionLocal() as db:
            if self.encounter_ids:
                bundle_ids = db.execute(
                    select(ResourceBundle.id).where(ResourceBundle.encounter_id.in_(self.encounter_ids))
                ).scalars().all()
                if bundle_ids:
                    db.execute(delete(ResourceBundleItem).where(ResourceBundleItem.bundle_id.in_(bundle_ids)))
                    db.execute(delete(ResourceBundle).where(ResourceBundle.id.in_(bundle_ids)))
                db.execute(delete(BedWaitingListEntry).where(BedWaitingListEntry.encounter_id.in_(self.encounter_ids)))
                db.execute(delete(Encounter).where(Encounter.id.in_(self.encounter_ids)))
            if self.patient_ids:
                db.execute(delete(Patient).where(Patient.id.in_(self.patient_ids)))
            if self.eq_id:
                db.execute(delete(EquipmentDevice).where(EquipmentDevice.id == self.eq_id))
            if self.bed_id:
                db.execute(delete(Bed).where(Bed.id == self.bed_id))
            if self.dept_id:
                db.execute(delete(Department).where(Department.id == self.dept_id))
            db.execute(delete(OutboxEvent).where(OutboxEvent.department == self.dept_name))
            db.execute(delete(OperationalActivity).where(OperationalActivity.summary.contains(self.tag)))
            if self.nurse_id:
                db.execute(delete(User).where(User.id == self.nurse_id))
            if self.admin_id:
                db.execute(delete(User).where(User.id == self.admin_id))
            db.commit()

    def test_20_simultaneous_requests_exactly_one_hold_succeeds(self) -> None:
        barrier = threading.Barrier(20)

        def worker(enc_id: uuid.UUID) -> tuple[int, str]:
            with TestClient(app) as client:
                login = client.post(
                    "/api/v1/auth/login",
                    json={"identifier": self.admin_email, "password": "StrongPass!123", "remember_me": False},
                )
                assert login.status_code == 200
                barrier.wait(timeout=20)
                res = client.post(
                    "/api/v1/resource-bundles/hold",
                    json={
                        "encounter_id": str(enc_id),
                        "require_bed": True,
                        "bed_category": "Critical Care",
                        "equipment_categories": [self.eq_cat],
                        "staff_role": "triage_nurse",
                        "hold_minutes": 10,
                    },
                )
                return res.status_code, str(enc_id)

        with ThreadPoolExecutor(max_workers=20) as pool:
            results = list(pool.map(worker, self.encounter_ids))

        codes = [r[0] for r in results]
        success_count = codes.count(201)
        conflict_count = codes.count(409)
        self.assertEqual(success_count, 1, f"Expected 1x201, got counts: 201={success_count}, 409={conflict_count}, all={codes}")
        self.assertEqual(conflict_count, 19, f"Expected 19x409, got counts: 201={success_count}, 409={conflict_count}, all={codes}")

        # Verify PostgreSQL invariants: strictly 1 HELD bundle, 3 active reservations (no duplicates, no partials)
        with SessionLocal() as db:
            bundles = db.execute(
                select(ResourceBundle).where(
                    ResourceBundle.encounter_id.in_(self.encounter_ids),
                    ResourceBundle.status == ResourceHoldStatus.HELD,
                )
            ).scalars().all()
            self.assertEqual(len(bundles), 1)

            items = db.execute(
                select(ResourceBundleItem).where(
                    ResourceBundleItem.bundle_id == bundles[0].id,
                    ResourceBundleItem.is_active.is_(True),
                )
            ).scalars().all()
            self.assertEqual(len(items), 3)
            self.assertEqual(sorted(i.resource_type for i in items), ["bed", "equipment", "staff"])

            bed_row = db.execute(select(Bed).where(Bed.id == self.bed_id)).scalar_one()
            eq_row = db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.eq_id)).scalar_one()
            self.assertEqual(bed_row.status, BedStatus.HELD)
            self.assertEqual(eq_row.status, EquipmentStatus.RESERVED)
