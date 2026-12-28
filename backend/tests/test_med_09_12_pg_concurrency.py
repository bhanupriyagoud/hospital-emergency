"""MED-09 & MED-12 Live PostgreSQL 18 Concurrency & Recovery Tests.

Verifies against real PostgreSQL 18:
- Test E (MED-12): 4 concurrent worker threads with independent PostgreSQL sessions
  using real `SELECT ... FOR UPDATE SKIP LOCKED` claim & deliver 10 pending outbox
  events with ZERO duplicate claims and all 10 marked DELIVERED.
- MED-09: Real PostgreSQL authoritative snapshot endpoint + durable replay filter.

All `PGM4O_*` records are deleted cleanly in tearDown (zero impact on real hospital data).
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
from app.models import Department, Encounter, OperationalActivity, OutboxEvent, Patient, ProcessedEvent, User
from app.models.enums import (
    CaseStatus,
    Gender,
    HospitalRole,
    OutboxDeliveryStatus,
    PriorityLevel,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.services.outbox import claim_and_deliver_batch, enqueue_outbox_event, process_idempotent_event


class Med09Med12PostgresLiveTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db_available = False
        self.tag = uuid.uuid4().hex[:6].upper()
        self.dept_name = f"PGM4O_ED_{self.tag}"
        self.other_dept = f"PGM4O_ICU_{self.tag}"
        self.event_ids: list[str] = []
        self.user_ids: list[uuid.UUID] = []
        self.dept_ids: list[uuid.UUID] = []
        self.pat_ids: list[uuid.UUID] = []
        self.enc_ids: list[uuid.UUID] = []

        try:
            with SessionLocal() as db:
                db.execute(select(1))
                self.db_available = True
                for idx in range(10):
                    eid = f"PGM4O-EVT-{self.tag}-{idx:02d}"
                    enqueue_outbox_event(
                        db,
                        event_id=eid,
                        event_type="encounter.status_changed",
                        aggregate_type="encounter",
                        aggregate_id=f"PGM4O-ENC-{idx:02d}",
                        department=self.dept_name,
                        payload={"idx": idx},
                    )
                    self.event_ids.append(eid)
                db.commit()
        except Exception as exc:
            self.skipTest(f"Live PostgreSQL not reachable: {exc}")

    def tearDown(self) -> None:
        if not self.db_available:
            return
        with SessionLocal() as db:
            db.execute(delete(ProcessedEvent).where(ProcessedEvent.event_id.like(f"%{self.tag}%")))
            db.execute(delete(OutboxEvent).where(OutboxEvent.department.in_([self.dept_name, self.other_dept])))
            if self.event_ids:
                db.execute(delete(OutboxEvent).where(OutboxEvent.event_id.in_(self.event_ids)))
            if self.enc_ids:
                db.execute(delete(Encounter).where(Encounter.id.in_(self.enc_ids)))
            if self.pat_ids:
                db.execute(delete(Patient).where(Patient.id.in_(self.pat_ids)))
            if self.dept_ids:
                db.execute(delete(Department).where(Department.id.in_(self.dept_ids)))
            db.execute(delete(OperationalActivity).where(OperationalActivity.summary.contains(self.tag)))
            if self.user_ids:
                db.execute(delete(User).where(User.id.in_(self.user_ids)))
            db.commit()

    def test_concurrent_workers_skip_locked_zero_duplicates(self) -> None:
        barrier = threading.Barrier(4)
        delivered_lock = threading.Lock()
        delivered_log: list[str] = []

        def worker(worker_num: int) -> dict[str, int]:
            barrier.wait(timeout=15)
            totals = {"claimed": 0, "delivered": 0}
            # Drain until all due rows are claimed by some worker
            for _ in range(5):
                with SessionLocal() as db:
                    res = claim_and_deliver_batch(
                        db,
                        worker_id=f"pg-worker-{worker_num}",
                        batch_size=3,
                        publisher=lambda ev: _record(ev["event_id"]),
                    )
                    totals["claimed"] += res["claimed"]
                    totals["delivered"] += res["delivered"]
                    if res["claimed"] == 0:
                        break
            return totals

        def _record(eid: str) -> None:
            if eid in self.event_ids:
                with delivered_lock:
                    delivered_log.append(eid)

        with ThreadPoolExecutor(max_workers=4) as pool:
            worker_totals = list(pool.map(worker, range(4)))

        # Strictly every single PGM4O event was claimed and delivered ONCE across 4 live PG workers!
        self.assertEqual(len(delivered_log), 10, f"Duplicate/missing delivery! log={delivered_log}, totals={worker_totals}")
        self.assertEqual(set(delivered_log), set(self.event_ids))

        with SessionLocal() as db:
            rows = db.execute(select(OutboxEvent).where(OutboxEvent.event_id.in_(self.event_ids))).scalars().all()
            self.assertEqual(len(rows), 10)
            self.assertTrue(all(r.delivery_status == OutboxDeliveryStatus.DELIVERED for r in rows))

            # Verify consumer idempotency under real PostgreSQL unique constraint
            dup_eid = f"PGM4O-IDEM-{self.tag}"
            applied = [
                process_idempotent_event(db, event_id=dup_eid, consumer_name="pg_consumer", apply_effect=lambda _s: "ok"),
                process_idempotent_event(db, event_id=dup_eid, consumer_name="pg_consumer", apply_effect=lambda _s: "ok"),
            ]
            self.assertEqual(applied, [True, False])

    def test_snapshot_endpoint_live_postgresql_department_isolation(self) -> None:
        now = datetime.now(timezone.utc)
        ed_email = f"pgm4o.ed.{self.tag.lower()}@hospital.local"
        with SessionLocal() as db:
            ed_user = User(
                staff_code=f"PGM4O-NRS-{self.tag}", username=f"pgm4o_ed_{self.tag.lower()}",
                email=ed_email, full_name="PGM4O ED Nurse", role=HospitalRole.TRIAGE_NURSE,
                department=self.dept_name, approval_status=StaffApprovalStatus.APPROVED,
                availability_status=StaffAvailabilityStatus.ON_DUTY,
                password_hash=hash_password("StrongPass!123"), is_active=True,
            )
            d1 = Department(code=f"OE{self.tag[:4]}", name=self.dept_name, total_beds=0, occupied_beds=0, is_synthetic_seed=True)
            d2 = Department(code=f"OI{self.tag[:4]}", name=self.other_dept, total_beds=0, occupied_beds=0, is_synthetic_seed=True)
            db.add_all([ed_user, d1, d2])
            db.flush()

            p1 = Patient(patient_code=f"PGM4O-P1-{self.tag}", full_name="ED Snap Pat", age=40, gender=Gender.MALE, contact_number="9876543210", address="Test", registered_at=now, is_synthetic_seed=True)
            p2 = Patient(patient_code=f"PGM4O-P2-{self.tag}", full_name="ICU Hidden Pat", age=50, gender=Gender.FEMALE, contact_number="9876543211", address="Test", registered_at=now, is_synthetic_seed=True)
            db.add_all([p1, p2])
            db.flush()

            e1 = Encounter(encounter_code=f"PGM4O-E1-{self.tag}", patient_id=p1.id, department=self.dept_name, department_id=d1.id, arrived_at=now, status=CaseStatus.TRIAGED, triage_priority=PriorityLevel.P1, version=1, is_synthetic_seed=True)
            e2 = Encounter(encounter_code=f"PGM4O-E2-{self.tag}", patient_id=p2.id, department=self.other_dept, department_id=d2.id, arrived_at=now, status=CaseStatus.TRIAGED, triage_priority=PriorityLevel.P1, version=1, is_synthetic_seed=True)
            db.add_all([e1, e2])
            db.commit()
            self.user_ids = [ed_user.id]
            self.dept_ids = [d1.id, d2.id]
            self.pat_ids = [p1.id, p2.id]
            self.enc_ids = [e1.id, e2.id]

        with TestClient(app) as client:
            self.assertEqual(client.post("/api/v1/auth/login", json={"identifier": ed_email, "password": "StrongPass!123", "remember_me": False}).status_code, 200)
            snap = client.get("/api/v1/events/snapshot")
            self.assertEqual(snap.status_code, 200, snap.text)
            codes = {e["encounter_code"] for e in snap.json()["patient_queue"]}
            self.assertIn(f"PGM4O-E1-{self.tag}", codes)
            self.assertNotIn(f"PGM4O-E2-{self.tag}", codes)
