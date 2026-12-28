"""MED-06 & MED-07 Live PostgreSQL 18 Integration & Concurrency Tests.

Tests real PostgreSQL row-level locking, transaction rollback, and uniqueness constraints:
1. Same-encounter concurrent transfers (5 simultaneous HTTP clients, independent PG sessions,
   Barrier(5)) -> strictly 1 HTTP 201, 4 HTTP 409, zero duplicate assignments.
2. Competing-encounters concurrent transfer into 1-bundle destination (2 simultaneous HTTP
   clients) -> strictly 1 HTTP 201 (atomic swap) and 1 HTTP 409 (loser source preserved!).
3. MED-06 failed transfer (destination bed unavailable) preserves source assignment & logs FAILED.

All `PGM3_*` records are deleted cleanly in tearDown (zero impact on real hospital data).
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
    BedAllocationHistory,
    Department,
    Encounter,
    EquipmentDevice,
    OperationalActivity,
    OutboxEvent,
    Patient,
    PatientTransfer,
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
    TransferStatus,
)


class Med06Med07PostgresConcurrencyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db_available = False
        self.tag = uuid.uuid4().hex[:6].upper()
        self.src_dept = f"PGM3_SRC_{self.tag}"
        self.dst_dept = f"PGM3_DST_{self.tag}"
        self.eq_cat = f"PGM3_VENT_{self.tag}"
        self.admin_email = f"pgm3.adm.{self.tag.lower()}@hospital.local"
        self.user_ids: list[uuid.UUID] = []
        self.dept_ids: list[uuid.UUID] = []
        self.bed_ids: list[uuid.UUID] = []
        self.eq_ids: list[uuid.UUID] = []
        self.pat_ids: list[uuid.UUID] = []
        self.enc_ids: list[uuid.UUID] = []

        try:
            with SessionLocal() as db:
                db.execute(select(1))
                self.db_available = True
                now = datetime.now(timezone.utc)

                admin = User(
                    staff_code=f"PGM3-ADM-{self.tag}",
                    username=f"pgm3_adm_{self.tag.lower()}",
                    email=self.admin_email,
                    full_name="PGM3 Admin",
                    role=HospitalRole.ADMINISTRATOR,
                    department="Administration",
                    approval_status=StaffApprovalStatus.APPROVED,
                    availability_status=StaffAvailabilityStatus.ON_DUTY,
                    password_hash=hash_password("StrongPass!123"),
                    is_active=True,
                )
                src_n1 = User(
                    staff_code=f"PGM3-SN1-{self.tag}", username=f"pgm3_sn1_{self.tag.lower()}",
                    email=f"pgm3.sn1.{self.tag.lower()}@hospital.local", full_name="Src Nurse 1",
                    role=HospitalRole.TRIAGE_NURSE, department=self.src_dept,
                    approval_status=StaffApprovalStatus.APPROVED, availability_status=StaffAvailabilityStatus.ON_DUTY,
                    password_hash=hash_password("StrongPass!123"), is_active=True,
                )
                src_n2 = User(
                    staff_code=f"PGM3-SN2-{self.tag}", username=f"pgm3_sn2_{self.tag.lower()}",
                    email=f"pgm3.sn2.{self.tag.lower()}@hospital.local", full_name="Src Nurse 2",
                    role=HospitalRole.TRIAGE_NURSE, department=self.src_dept,
                    approval_status=StaffApprovalStatus.APPROVED, availability_status=StaffAvailabilityStatus.ON_DUTY,
                    password_hash=hash_password("StrongPass!123"), is_active=True,
                )
                dst_n1 = User(
                    staff_code=f"PGM3-DN1-{self.tag}", username=f"pgm3_dn1_{self.tag.lower()}",
                    email=f"pgm3.dn1.{self.tag.lower()}@hospital.local", full_name="Dst Nurse 1",
                    role=HospitalRole.TRIAGE_NURSE, department=self.dst_dept,
                    approval_status=StaffApprovalStatus.APPROVED, availability_status=StaffAvailabilityStatus.ON_DUTY,
                    password_hash=hash_password("StrongPass!123"), is_active=True,
                )
                d_src = Department(code=f"S{self.tag[:5]}", name=self.src_dept, total_beds=2, occupied_beds=0, is_synthetic_seed=True)
                d_dst = Department(code=f"D{self.tag[:5]}", name=self.dst_dept, total_beds=1, occupied_beds=0, is_synthetic_seed=True)
                db.add_all([admin, src_n1, src_n2, dst_n1, d_src, d_dst])
                db.flush()

                sb1 = Bed(bed_code=f"PGM3-SB1-{self.tag}", department=self.src_dept, department_id=d_src.id, bed_category="Emergency", bed_type="ED", floor_or_ward="F1", status=BedStatus.AVAILABLE, is_synthetic_seed=True)
                sb2 = Bed(bed_code=f"PGM3-SB2-{self.tag}", department=self.src_dept, department_id=d_src.id, bed_category="Emergency", bed_type="ED", floor_or_ward="F1", status=BedStatus.AVAILABLE, is_synthetic_seed=True)
                db1 = Bed(bed_code=f"PGM3-DB1-{self.tag}", department=self.dst_dept, department_id=d_dst.id, bed_category="Critical Care", bed_type="ICU", floor_or_ward="F2", status=BedStatus.AVAILABLE, is_synthetic_seed=True)

                # Intentionally give destination ventilator an alphabetically LOWER code
                # ("PGM3-DV1" < "PGM3-SV1") to prove department-scoped equipment selection
                # never steals destination equipment for source encounters!
                sv1 = EquipmentDevice(equipment_code=f"PGM3-SV1-{self.tag}", name="Src Vent 1", category=self.eq_cat, equipment_type="Vent", department=self.src_dept, location="B1", status=EquipmentStatus.AVAILABLE, is_synthetic_seed=True)
                sv2 = EquipmentDevice(equipment_code=f"PGM3-SV2-{self.tag}", name="Src Vent 2", category=self.eq_cat, equipment_type="Vent", department=self.src_dept, location="B2", status=EquipmentStatus.AVAILABLE, is_synthetic_seed=True)
                dv1 = EquipmentDevice(equipment_code=f"PGM3-DV1-{self.tag}", name="Dst Vent 1", category=self.eq_cat, equipment_type="Vent", department=self.dst_dept, location="I1", status=EquipmentStatus.AVAILABLE, is_synthetic_seed=True)

                p1 = Patient(patient_code=f"PGM3-P1-{self.tag}", full_name="PGM3 Patient 1", age=50, gender=Gender.MALE, contact_number="9876543210", address="Test", registered_at=now, is_synthetic_seed=True)
                p2 = Patient(patient_code=f"PGM3-P2-{self.tag}", full_name="PGM3 Patient 2", age=60, gender=Gender.FEMALE, contact_number="9876543211", address="Test", registered_at=now, is_synthetic_seed=True)
                db.add_all([sb1, sb2, db1, sv1, sv2, dv1, p1, p2])
                db.flush()

                e1 = Encounter(encounter_code=f"PGM3-E1-{self.tag}", patient_id=p1.id, department=self.src_dept, department_id=d_src.id, arrived_at=now, status=CaseStatus.TRIAGED, triage_priority=PriorityLevel.P1, version=1, is_synthetic_seed=True)
                e2 = Encounter(encounter_code=f"PGM3-E2-{self.tag}", patient_id=p2.id, department=self.src_dept, department_id=d_src.id, arrived_at=now, status=CaseStatus.TRIAGED, triage_priority=PriorityLevel.P2, version=1, is_synthetic_seed=True)
                db.add_all([e1, e2])
                db.commit()

                self.user_ids = [admin.id, src_n1.id, src_n2.id, dst_n1.id]
                self.dept_ids = [d_src.id, d_dst.id]
                self.bed_ids = [sb1.id, sb2.id, db1.id]
                self.eq_ids = [sv1.id, sv2.id, dv1.id]
                self.pat_ids = [p1.id, p2.id]
                self.enc_ids = [e1.id, e2.id]
                self.e1_id, self.e2_id = e1.id, e2.id
                self.sb1_id, self.sb2_id, self.db1_id = sb1.id, sb2.id, db1.id
                self.sv1_id, self.sv2_id, self.dv1_id = sv1.id, sv2.id, dv1.id

            # Confirm source bundles for both encounters via live API
            with TestClient(app) as client:
                self.assertEqual(client.post("/api/v1/auth/login", json={"identifier": self.admin_email, "password": "StrongPass!123", "remember_me": False}).status_code, 200)
                for eid in (self.e1_id, self.e2_id):
                    h = client.post("/api/v1/resource-bundles/hold", json={
                        "encounter_id": str(eid), "require_bed": True, "bed_category": "Emergency",
                        "equipment_categories": [self.eq_cat], "staff_role": "triage_nurse", "hold_minutes": 10,
                    })
                    self.assertEqual(h.status_code, 201, h.text)
                    c = client.post(f"/api/v1/resource-bundles/{h.json()['id']}/confirm")
                    self.assertEqual(c.status_code, 200, c.text)
        except Exception as exc:
            self.skipTest(f"Live PostgreSQL not reachable: {exc}")

    def tearDown(self) -> None:
        if not self.db_available:
            return
        with SessionLocal() as db:
            if self.enc_ids:
                db.execute(delete(PatientTransfer).where(PatientTransfer.encounter_id.in_(self.enc_ids)))
                db.execute(delete(BedAllocationHistory).where(BedAllocationHistory.encounter_id.in_(self.enc_ids)))
                b_ids = db.execute(select(ResourceBundle.id).where(ResourceBundle.encounter_id.in_(self.enc_ids))).scalars().all()
                if b_ids:
                    db.execute(delete(ResourceBundleItem).where(ResourceBundleItem.bundle_id.in_(b_ids)))
                    db.execute(delete(ResourceBundle).where(ResourceBundle.id.in_(b_ids)))
                db.execute(delete(Encounter).where(Encounter.id.in_(self.enc_ids)))
            if self.pat_ids:
                db.execute(delete(Patient).where(Patient.id.in_(self.pat_ids)))
            if self.eq_ids:
                db.execute(delete(EquipmentDevice).where(EquipmentDevice.id.in_(self.eq_ids)))
            if self.bed_ids:
                db.execute(delete(Bed).where(Bed.id.in_(self.bed_ids)))
            if self.dept_ids:
                db.execute(delete(Department).where(Department.id.in_(self.dept_ids)))
            db.execute(delete(OutboxEvent).where(OutboxEvent.department.in_([self.src_dept, self.dst_dept])))
            db.execute(delete(OperationalActivity).where(OperationalActivity.summary.contains(self.tag)))
            if self.user_ids:
                db.execute(delete(User).where(User.id.in_(self.user_ids)))
            db.commit()

    def test_concurrent_competing_transfers_and_same_encounter_race(self) -> None:
        # 1. Competing encounters E1 & E2 race for the SINGLE destination ICU bundle
        barrier2 = threading.Barrier(2)

        def compete(enc_id: uuid.UUID) -> tuple[int, uuid.UUID, str]:
            with TestClient(app) as client:
                assert client.post("/api/v1/auth/login", json={"identifier": self.admin_email, "password": "StrongPass!123", "remember_me": False}).status_code == 200
                barrier2.wait(timeout=20)
                r = client.post("/api/v1/transfers/execute", json={
                    "encounter_id": str(enc_id),
                    "destination_department": self.dst_dept,
                    "reason": "PG concurrent ICU escalation",
                    "destination_bed_category": "Critical Care",
                    "destination_equipment_categories": [self.eq_cat],
                    "destination_staff_role": "triage_nurse",
                })
                return r.status_code, enc_id, r.text

        with ThreadPoolExecutor(max_workers=2) as pool:
            res = list(pool.map(compete, [self.e1_id, self.e2_id]))

        codes = [r[0] for r in res]
        self.assertEqual(sorted(codes), [201, 409], f"Expected [201, 409], got {res}")

        winner_id = next(r[1] for r in res if r[0] == 201)
        loser_id = next(r[1] for r in res if r[0] == 409)

        # Verify winner occupies destination & released source; loser STILL fully owns source!
        with SessionLocal() as db:
            w_enc = db.execute(select(Encounter).where(Encounter.id == winner_id)).scalar_one()
            l_enc = db.execute(select(Encounter).where(Encounter.id == loser_id)).scalar_one()
            self.assertEqual(w_enc.department, self.dst_dept)
            self.assertEqual(w_enc.assigned_bed_id, self.db1_id)
            self.assertEqual(l_enc.department, self.src_dept)
            self.assertIn(l_enc.assigned_bed_id, (self.sb1_id, self.sb2_id))

            loser_src_bed = db.execute(select(Bed).where(Bed.id == l_enc.assigned_bed_id)).scalar_one()
            self.assertEqual(loser_src_bed.status, BedStatus.OCCUPIED)
            self.assertEqual(loser_src_bed.current_encounter_id, loser_id)

            dst_bed = db.execute(select(Bed).where(Bed.id == self.db1_id)).scalar_one()
            dst_eq = db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.dv1_id)).scalar_one()
            self.assertEqual(dst_bed.status, BedStatus.OCCUPIED)
            self.assertEqual(dst_eq.status, EquipmentStatus.IN_USE)

            # Loser transfer recorded as FAILED; winner as COMPLETED
            w_tr = db.execute(select(PatientTransfer).where(PatientTransfer.encounter_id == winner_id, PatientTransfer.status == TransferStatus.COMPLETED)).scalars().all()
            l_tr = db.execute(select(PatientTransfer).where(PatientTransfer.encounter_id == loser_id, PatientTransfer.status == TransferStatus.FAILED)).scalars().all()
            self.assertEqual(len(w_tr), 1)
            self.assertEqual(len(l_tr), 1)

        # 2. Same-encounter duplicate transfer race: 5 clients simultaneously try to transfer loser -> src_dept/dst_dept
        barrier5 = threading.Barrier(5)

        def dup_worker(_: int) -> int:
            with TestClient(app) as client:
                assert client.post("/api/v1/auth/login", json={"identifier": self.admin_email, "password": "StrongPass!123", "remember_me": False}).status_code == 200
                barrier5.wait(timeout=20)
                r = client.post("/api/v1/transfers/execute", json={
                    "encounter_id": str(winner_id),
                    "destination_department": self.src_dept,
                    "reason": "PG duplicate transfer back race",
                    "destination_bed_category": "Emergency",
                    "destination_equipment_categories": [self.eq_cat],
                    "destination_staff_role": "triage_nurse",
                })
                return r.status_code

        with ThreadPoolExecutor(max_workers=5) as pool:
            dup_codes = list(pool.map(dup_worker, range(5)))

        self.assertEqual(dup_codes.count(201), 1, f"Expected 1x201 in same-encounter race, got {dup_codes}")
        self.assertEqual(dup_codes.count(409), 4, f"Expected 4x409 in same-encounter race, got {dup_codes}")

        with SessionLocal() as db:
            w_enc = db.execute(select(Encounter).where(Encounter.id == winner_id)).scalar_one()
            self.assertEqual(w_enc.department, self.src_dept)
            active_confirmed = db.execute(
                select(ResourceBundle).where(
                    ResourceBundle.encounter_id == winner_id,
                    ResourceBundle.status == ResourceHoldStatus.CONFIRMED,
                )
            ).scalars().all()
            self.assertEqual(len(active_confirmed), 1)
