"""Phase 4 Acceptance Tests: MED-09 (Real-Time SSE & Snapshot Recovery) and MED-12 (Transactional Outbox)."""

import asyncio
from datetime import datetime, timedelta, timezone
import unittest
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.clock import FrozenClock, reset_clock, set_clock
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import (
    Base,
    Bed,
    Department,
    EquipmentDevice,
    OperationalActivity,
    OutboxEvent,
    Patient,
    ProcessedEvent,
    User,
)
from app.models.enums import (
    BedStatus,
    EquipmentStatus,
    Gender,
    HospitalRole,
    OutboxDeliveryStatus,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.services.events import MAX_SUBSCRIBER_QUEUE, RealTimeEventHub
from app.services.outbox import (
    STALE_LOCK_SECONDS,
    claim_and_deliver_batch,
    compute_backoff_seconds,
    enqueue_outbox_event,
    list_replay_events_from_db,
    process_idempotent_event,
)


class MedPhase4RealtimeOutboxTests(unittest.TestCase):
    ED = "Emergency Department (ED)"
    ICU = "Intensive Care Unit (ICU)"

    def setUp(self) -> None:
        self.frozen = FrozenClock(datetime(2026, 12, 24, 14, 0, 0, tzinfo=timezone.utc))
        set_clock(self.frozen)
        self.prev_worker_flag = get_settings().outbox_worker_enabled
        get_settings().outbox_worker_enabled = False

        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.SessionLocal()

        self.admin = self._make_user("STF-ADM-P4", "adm_p4", "adm.p4@hospital.local", HospitalRole.ADMINISTRATOR, "Administration")
        self.ed_nurse = self._make_user("STF-ED-P4", "ed_p4", "ed.p4@hospital.local", HospitalRole.TRIAGE_NURSE, self.ED)
        self.icu_nurse = self._make_user("STF-ICU-P4", "icu_p4", "icu.p4@hospital.local", HospitalRole.TRIAGE_NURSE, self.ICU)

        d_ed = Department(code="ED", name=self.ED, total_beds=1, occupied_beds=0)
        d_icu = Department(code="ICU", name=self.ICU, total_beds=1, occupied_beds=0)
        self.db.add_all([d_ed, d_icu])
        self.db.flush()
        self.db.add_all([
            Bed(bed_code="ED-B1", department=self.ED, department_id=d_ed.id, bed_category="Emergency", bed_type="ED", floor_or_ward="F1", status=BedStatus.AVAILABLE),
            Bed(bed_code="ICU-B1", department=self.ICU, department_id=d_icu.id, bed_category="Critical Care", bed_type="ICU", floor_or_ward="F2", status=BedStatus.AVAILABLE),
            EquipmentDevice(equipment_code="ED-V1", name="ED Vent", category="Ventilators", equipment_type="ED", department=self.ED, location="B1", status=EquipmentStatus.AVAILABLE),
        ])
        self.db.commit()

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        get_settings().outbox_worker_enabled = self.prev_worker_flag
        reset_clock()
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def _make_user(self, code: str, username: str, email: str, role: HospitalRole, dept: str) -> User:
        u = User(
            staff_code=code, username=username, email=email, full_name=f"User {username}",
            role=role, department=dept, approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.ON_DUTY,
            password_hash=hash_password("StrongPass!123"), is_active=True,
        )
        self.db.add(u)
        self.db.commit()
        self.db.refresh(u)
        return u

    def _login(self, email: str) -> None:
        r = self.client.post("/api/v1/auth/login", json={"identifier": email, "password": "StrongPass!123", "remember_me": False})
        self.assertEqual(r.status_code, 200, r.text)

    # ── MED-12 Test A: Atomic outbox creation & rollback ──────────────────────
    def test_med_12_a_atomic_outbox_creation_and_rollback(self) -> None:
        self._login(self.admin.email)

        # Successful registration creates BOTH encounter AND outbox event atomically
        reg = self.client.post(
            "/api/v1/encounters",
            json={
                "full_name": "Outbox Patient",
                "age": 40,
                "gender": "male",
                "contact_number": "9876543210",
                "address": "12 Med Way",
                "department": self.ED,
                "triage_priority": "P2",
                "status": "triaged",
            },
        )
        self.assertEqual(reg.status_code, 201, reg.text)
        enc_id = reg.json()["encounter"]["id"]

        events = self.db.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == enc_id)).scalars().all()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].event_type, "encounter.registered")
        self.assertEqual(events[0].delivery_status, OutboxDeliveryStatus.PENDING)

        # Forced rollback: NEITHER business row NOR outbox row persists!
        bad_id = uuid.uuid4()
        p = Patient(
            id=bad_id, patient_code="PAT-RB-1", full_name="Rollback Patient", age=33,
            gender=Gender.FEMALE, contact_number="9876543210", address="Rollback Rd",
            registered_at=self.frozen.now(),
        )
        self.db.add(p)
        enqueue_outbox_event(
            self.db,
            event_type="encounter.registered",
            aggregate_type="patient",
            aggregate_id=bad_id,
            department=self.ED,
            payload={"test": True},
        )
        self.db.rollback()

        self.assertIsNone(self.db.execute(select(Patient).where(Patient.id == bad_id)).scalar_one_or_none())
        self.assertEqual(len(self.db.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == str(bad_id))).scalars().all()), 0)

    # ── MED-12 Test B: Retry with bounded exponential backoff ─────────────────
    def test_med_12_b_transient_failure_retry_and_backoff(self) -> None:
        enqueue_outbox_event(
            self.db,
            event_type="encounter.priority_changed",
            aggregate_type="encounter",
            aggregate_id="ENC-RETRY-1",
            department=self.ED,
            payload={"new_priority": "P1"},
        )
        self.db.commit()

        # First attempt fails transiently
        def fail_once(_ev):
            raise RuntimeError("Transient broker outage")

        res1 = claim_and_deliver_batch(self.db, worker_id="w-1", publisher=fail_once)
        self.assertEqual(res1, {"claimed": 1, "delivered": 0, "retried": 1, "failed": 0})

        ev = self.db.execute(select(OutboxEvent)).scalar_one()
        self.assertEqual(ev.delivery_status, OutboxDeliveryStatus.PENDING)
        self.assertEqual(ev.attempt_count, 1)
        self.assertIn("Transient broker outage", ev.last_error or "")
        self.assertEqual(compute_backoff_seconds(1), 2)
        self.assertEqual(compute_backoff_seconds(10), 300)  # bounded cap

        # Immediately re-running BEFORE backoff elapses should NOT claim it yet
        res_early = claim_and_deliver_batch(self.db, worker_id="w-1", publisher=lambda _e: None)
        self.assertEqual(res_early["claimed"], 0)

        # Advance clock past backoff -> retry succeeds!
        self.frozen.advance(seconds=5)
        delivered: list[dict] = []
        res2 = claim_and_deliver_batch(self.db, worker_id="w-1", publisher=lambda e: delivered.append(e))
        self.assertEqual(res2, {"claimed": 1, "delivered": 1, "retried": 0, "failed": 0})
        self.assertEqual(len(delivered), 1)

        self.db.expire_all()
        ev = self.db.execute(select(OutboxEvent)).scalar_one()
        self.assertEqual(ev.delivery_status, OutboxDeliveryStatus.DELIVERED)
        self.assertEqual(ev.attempt_count, 2)
        self.assertIsNotNone(ev.delivered_at)
        self.assertIsNone(ev.last_error)

    # ── MED-12 Test C: Duplicate delivery & consumer idempotency ──────────────
    def test_med_12_c_idempotent_consumer_deduplicates_duplicates(self) -> None:
        counter = {"applied": 0}

        def apply_effect(db: Session) -> str:
            counter["applied"] += 1
            db.add(OperationalActivity(category="Test", summary="Once only", actor_role="System"))
            return "applied_once"

        first = process_idempotent_event(self.db, event_id="EVT-DUP-001", consumer_name="queue_proj", apply_effect=apply_effect)
        second = process_idempotent_event(self.db, event_id="EVT-DUP-001", consumer_name="queue_proj", apply_effect=apply_effect)
        third = process_idempotent_event(self.db, event_id="EVT-DUP-001", consumer_name="queue_proj", apply_effect=apply_effect)

        self.assertTrue(first)
        self.assertFalse(second)
        self.assertFalse(third)
        self.assertEqual(counter["applied"], 1)
        markers = self.db.execute(select(ProcessedEvent).where(ProcessedEvent.event_id == "EVT-DUP-001")).scalars().all()
        self.assertEqual(len(markers), 1)

    # ── MED-12 Test D: Crash after commit / stale processing lease recovery ───
    def test_med_12_d_crash_recovery_reclaims_stale_processing_event(self) -> None:
        ev = enqueue_outbox_event(
            self.db,
            event_type="bed.assigned",
            aggregate_type="encounter",
            aggregate_id="ENC-CRASH-1",
            department=self.ED,
            payload={"bed_code": "ED-B1"},
        )
        # Simulate worker claiming then crashing before marking DELIVERED
        ev.delivery_status = OutboxDeliveryStatus.PROCESSING
        ev.locked_by = "crashed-worker-99"
        ev.locked_at = self.frozen.now() - timedelta(seconds=STALE_LOCK_SECONDS + 5)
        self.db.commit()

        received: list[str] = []
        res = claim_and_deliver_batch(self.db, worker_id="recovered-worker-1", publisher=lambda e: received.append(e["event_id"]))
        self.assertEqual(res["delivered"], 1)
        self.assertEqual(received, [ev.event_id])

        self.db.expire_all()
        refreshed = self.db.execute(select(OutboxEvent).where(OutboxEvent.id == ev.id)).scalar_one()
        self.assertEqual(refreshed.delivery_status, OutboxDeliveryStatus.DELIVERED)

    # ── MED-09: Real-time fan-out, RBAC scoping, disconnect, replay & snapshot ─
    def test_med_09_hub_scoping_overflow_replay_and_authoritative_snapshot(self) -> None:
        # 1. Hub scoping & bounded queue overflow protection
        async def _check_hub() -> None:
            loop = asyncio.get_running_loop()
            hub = RealTimeEventHub(replay_size=50)
            ed_id, ed_q = hub.subscribe(role=HospitalRole.TRIAGE_NURSE, scoped_department=self.ED, loop=loop)
            icu_id, icu_q = hub.subscribe(role=HospitalRole.TRIAGE_NURSE, scoped_department=self.ICU, loop=loop)
            adm_id, adm_q = hub.subscribe(role=HospitalRole.ADMINISTRATOR, scoped_department=None, loop=loop)
            pat_id, pat_q = hub.subscribe(role=HospitalRole.PATIENT, scoped_department=self.ED, loop=loop)

            hub.publish({
                "event_id": "EVT-ED-1", "event_type": "encounter.registered",
                "department": self.ED, "timestamp": self.frozen.now().isoformat(), "payload": {},
            })
            await asyncio.sleep(0)
            self.assertEqual(ed_q.qsize(), 1)
            self.assertEqual(adm_q.qsize(), 1)
            self.assertEqual(icu_q.qsize(), 0)  # ICU nurse must NOT receive ED event!
            self.assertEqual(pat_q.qsize(), 0)  # Patient must NOT receive staff event!

            # Overflow protection: bounded queue never exceeds MAX_SUBSCRIBER_QUEUE & emits resync.required
            for i in range(MAX_SUBSCRIBER_QUEUE + 5):
                hub.publish({
                    "event_id": f"EVT-OVF-{i}", "event_type": "encounter.status_changed",
                    "department": self.ED, "timestamp": self.frozen.now().isoformat(), "payload": {},
                })
            await asyncio.sleep(0)
            self.assertLessEqual(ed_q.qsize(), MAX_SUBSCRIBER_QUEUE)
            drained = []
            while not ed_q.empty():
                drained.append(ed_q.get_nowait())
            self.assertTrue(any(item["event_type"] == "resync.required" for item in drained))

            # Clean unsubscribe
            hub.unsubscribe(ed_id)
            hub.unsubscribe(icu_id)
            hub.unsubscribe(adm_id)
            hub.unsubscribe(pat_id)
            self.assertEqual(hub.subscriber_count, 0)

        asyncio.run(_check_hub())

        # 2. Simulate disconnect + 3 operational updates + reconnect replay + authoritative snapshot
        self._login(self.admin.email)
        r1 = self.client.post("/api/v1/encounters", json={
            "full_name": "Snap Patient ED", "age": 31, "gender": "female", "contact_number": "9876543210",
            "address": "1 ED St", "department": self.ED, "triage_priority": "P2", "status": "triaged",
        })
        self.assertEqual(r1.status_code, 201)
        enc_ed_id = r1.json()["encounter"]["id"]
        anchor_event_id = self.db.execute(select(OutboxEvent.event_id).where(OutboxEvent.aggregate_id == enc_ed_id)).scalar_one()

        # Perform 3 separate operational updates while client is "disconnected"
        self.frozen.advance(seconds=1)
        r2 = self.client.patch(f"/api/v1/encounters/{enc_ed_id}", json={"version": 1, "triage_priority": "P1", "priority_reason": "Worsened"})
        self.assertEqual(r2.status_code, 200)

        self.frozen.advance(seconds=1)
        r3 = self.client.post("/api/v1/resource-bundles/hold", json={
            "encounter_id": enc_ed_id, "require_bed": True, "bed_category": "Emergency",
            "equipment_categories": ["Ventilators"], "staff_role": "triage_nurse", "hold_minutes": 10,
        })
        self.assertEqual(r3.status_code, 201)

        self.frozen.advance(seconds=1)
        r4 = self.client.post("/api/v1/encounters", json={
            "full_name": "ICU Secret Patient", "age": 60, "gender": "male", "contact_number": "9876543219",
            "address": "99 ICU Ave", "department": self.ICU, "triage_priority": "P1", "status": "awaiting_bed",
        })
        self.assertEqual(r4.status_code, 201)

        # Replay for ED nurse MUST include the 2 ED updates and MUST EXCLUDE the ICU event!
        ed_replay = list_replay_events_from_db(
            self.db, last_event_id=anchor_event_id, role=HospitalRole.TRIAGE_NURSE, scoped_department=self.ED
        )
        self.assertEqual([e["event_type"] for e in ed_replay], ["encounter.priority_changed", "bundle.held"])

        # Outbox stats allowed for ADMIN, blocked for ED nurse (403)
        self.assertEqual(self.client.get("/api/v1/events/outbox/stats").status_code, 200)

        # Authoritative snapshot for ED nurse contains updated ED P1 + HELD bundle, ZERO ICU data!
        self._login(self.ed_nurse.email)
        self.assertEqual(self.client.get("/api/v1/events/outbox/stats").status_code, 403)

        snap = self.client.get("/api/v1/events/snapshot")
        self.assertEqual(snap.status_code, 200, snap.text)
        body = snap.json()
        self.assertEqual(body["department_scope"], self.ED.lower())
        queue_depts = {e["department"] for e in body["patient_queue"]}
        self.assertEqual(queue_depts, {self.ED})
        self.assertEqual(body["patient_queue"][0]["triage_priority"], "P1")
        self.assertEqual(len(body["resource_bundles"]), 1)
        self.assertEqual(body["resource_bundles"][0]["status"], "held")
