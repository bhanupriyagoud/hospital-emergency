"""MED-08 Live PostgreSQL Concurrency Test: two simultaneous HTTP clients updating version 1.

Runs against the configured PostgreSQL database, creates isolated `PGC-*` records,
fires two simultaneous PATCH /api/v1/encounters/{id} requests synchronized with a Barrier,
verifies exactly one returns 200 (version=2) and the other returns 409 Conflict,
and deletes all `PGC-*` records cleanly in tearDown (zero impact on existing data).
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
from app.models import Encounter, OperationalActivity, OutboxEvent, Patient, User
from app.models.enums import (
    CaseStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)


class Med08PostgresConcurrencyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db_available = False
        self.suffix = uuid.uuid4().hex[:6].upper()
        self.user_a_id: uuid.UUID | None = None
        self.user_b_id: uuid.UUID | None = None
        self.patient_id: uuid.UUID | None = None
        self.encounter_id: uuid.UUID | None = None
        self.enc_code = f"PGC-ENC-{self.suffix}"
        self.pat_code = f"PGC-PAT-{self.suffix}"
        self.email_a = f"pgc.a.{self.suffix.lower()}@hospital.local"
        self.email_b = f"pgc.b.{self.suffix.lower()}@hospital.local"

        try:
            with SessionLocal() as db:
                db.execute(select(1))
                self.db_available = True

                user_a = User(
                    staff_code=f"PGC-SA-{self.suffix}",
                    username=f"pgc_a_{self.suffix.lower()}",
                    email=self.email_a,
                    full_name="PGC User A",
                    role=HospitalRole.EMERGENCY_COORDINATOR,
                    department="Emergency Department (ED)",
                    approval_status=StaffApprovalStatus.APPROVED,
                    availability_status=StaffAvailabilityStatus.ON_DUTY,
                    password_hash=hash_password("StrongPass!123"),
                    is_active=True,
                )
                user_b = User(
                    staff_code=f"PGC-SB-{self.suffix}",
                    username=f"pgc_b_{self.suffix.lower()}",
                    email=self.email_b,
                    full_name="PGC User B",
                    role=HospitalRole.EMERGENCY_COORDINATOR,
                    department="Emergency Department (ED)",
                    approval_status=StaffApprovalStatus.APPROVED,
                    availability_status=StaffAvailabilityStatus.ON_DUTY,
                    password_hash=hash_password("StrongPass!123"),
                    is_active=True,
                )
                patient = Patient(
                    patient_code=self.pat_code,
                    full_name="PGC Synthetic Patient",
                    age=41,
                    gender=Gender.FEMALE,
                    contact_number="9876543210",
                    address="PGC Test Address",
                    registered_at=datetime.now(timezone.utc),
                    is_synthetic_seed=True,
                )
                db.add_all([user_a, user_b, patient])
                db.flush()

                encounter = Encounter(
                    encounter_code=self.enc_code,
                    patient_id=patient.id,
                    department="Emergency Department (ED)",
                    arrived_at=datetime.now(timezone.utc),
                    status=CaseStatus.TRIAGED,
                    triage_priority=PriorityLevel.P2,
                    chief_complaint="Initial complaint",
                    version=1,
                    is_synthetic_seed=True,
                )
                db.add(encounter)
                db.commit()

                self.user_a_id = user_a.id
                self.user_b_id = user_b.id
                self.patient_id = patient.id
                self.encounter_id = encounter.id
        except Exception as exc:
            self.skipTest(f"Live PostgreSQL not reachable in this environment: {exc}")

    def tearDown(self) -> None:
        if not self.db_available:
            return
        with SessionLocal() as db:
            db.execute(
                delete(OutboxEvent).where(
                    OutboxEvent.payload_json.contains(self.enc_code)
                )
            )
            db.execute(
                delete(OperationalActivity).where(
                    OperationalActivity.summary.contains(self.enc_code)
                )
            )
            if self.encounter_id:
                db.execute(delete(Encounter).where(Encounter.id == self.encounter_id))
            if self.patient_id:
                db.execute(delete(Patient).where(Patient.id == self.patient_id))
            if self.user_a_id:
                db.execute(delete(User).where(User.id == self.user_a_id))
            if self.user_b_id:
                db.execute(delete(User).where(User.id == self.user_b_id))
            db.commit()

    def test_two_simultaneous_http_clients_one_wins_one_gets_409(self) -> None:
        barrier = threading.Barrier(2)

        def worker(email: str, label: str) -> tuple[int, dict]:
            with TestClient(app) as client:
                login = client.post(
                    "/api/v1/auth/login",
                    json={"identifier": email, "password": "StrongPass!123", "remember_me": False},
                )
                assert login.status_code == 200
                barrier.wait(timeout=10)
                res = client.patch(
                    f"/api/v1/encounters/{self.encounter_id}",
                    json={"version": 1, "chief_complaint": f"Updated by {label}"},
                )
                return res.status_code, res.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_a = pool.submit(worker, self.email_a, "ClientA")
            f_b = pool.submit(worker, self.email_b, "ClientB")
            res_a = f_a.result(timeout=20)
            res_b = f_b.result(timeout=20)

        statuses = sorted([res_a[0], res_b[0]])
        self.assertEqual(statuses, [200, 409], f"Expected [200, 409], got {res_a}, {res_b}")

        winner_body = res_a[1] if res_a[0] == 200 else res_b[1]
        self.assertEqual(winner_body["version"], 2)

        # Verify persisted PostgreSQL state matches winner at version 2
        with SessionLocal() as db:
            row = db.execute(
                select(Encounter).where(Encounter.id == self.encounter_id)
            ).scalar_one()
            self.assertEqual(row.version, 2)
            self.assertEqual(row.chief_complaint, winner_body["chief_complaint"])
