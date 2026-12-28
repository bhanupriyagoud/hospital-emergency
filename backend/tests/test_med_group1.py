"""Phase 1 Acceptance Tests: MED-01, MED-02, MED-08, MED-10, and MED-11."""

from datetime import datetime, timedelta, timezone
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import (
    Base,
    Bed,
    BedWaitingListEntry,
    Department,
    EmergencyCase,
    Encounter,
    Patient,
    PriorityChangeRecord,
    SupervisorOverrideAudit,
    User,
)
from app.models.enums import (
    BedStatus,
    CaseStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
    WaitingListStatus,
)
from app.services.beds import list_waiting_list
from app.services.dashboard import get_dashboard_summary, list_patient_queue
from app.services.patient import list_encounters


class MedGroup1AcceptanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.SessionLocal()

        self.admin = self._make_user(
            "admin_med", "admin.med@hospital.local", HospitalRole.ADMINISTRATOR, "Administration"
        )
        self.coord = self._make_user(
            "coord_med", "coord.med@hospital.local", HospitalRole.EMERGENCY_COORDINATOR, "Emergency Department (ED)"
        )
        self.ed_doc = self._make_user(
            "ed_doc", "ed.doc@hospital.local", HospitalRole.PHYSICIAN, "Emergency Department (ED)"
        )
        self.icu_doc = self._make_user(
            "icu_doc", "icu.doc@hospital.local", HospitalRole.PHYSICIAN, "Intensive Care Unit (ICU)"
        )

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def _make_user(self, username: str, email: str, role: HospitalRole, dept: str) -> User:
        u = User(
            staff_code=f"STF-{username.upper()}",
            username=username,
            email=email,
            full_name=f"Test {username}",
            role=role,
            department=dept,
            approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.ON_DUTY,
            password_hash=hash_password("StrongPass!123"),
            is_active=True,
        )
        self.db.add(u)
        self.db.commit()
        self.db.refresh(u)
        return u

    def _login(self, email: str) -> None:
        self.client.cookies.clear()
        res = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": email, "password": "StrongPass!123", "remember_me": False},
        )
        self.assertEqual(res.status_code, 200)

    def _create_encounter_direct(
        self,
        *,
        pat_code: str,
        name: str,
        enc_code: str,
        dept: str,
        priority: PriorityLevel,
        arrived_at: datetime,
        status: CaseStatus = CaseStatus.TRIAGED,
    ) -> tuple[Patient, Encounter]:
        p = Patient(
            patient_code=pat_code,
            full_name=name,
            age=40,
            gender=Gender.FEMALE,
            contact_number="9876543210",
            address="12 Test Road",
            registered_at=arrived_at,
        )
        self.db.add(p)
        self.db.flush()
        e = Encounter(
            encounter_code=enc_code,
            patient_id=p.id,
            department=dept,
            arrived_at=arrived_at,
            status=status,
            triage_priority=priority,
            version=1,
        )
        self.db.add(e)
        self.db.commit()
        self.db.refresh(p)
        self.db.refresh(e)
        return p, e

    def test_med_01_p1_appears_before_earlier_p2_and_priority_change_audited(self) -> None:
        base_time = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
        # P2 arrives 15 minutes BEFORE P1
        self._create_encounter_direct(
            pat_code="PAT-M1-P2",
            name="Earlier P2",
            enc_code="ENC-M1-002",
            dept="Emergency Department (ED)",
            priority=PriorityLevel.P2,
            arrived_at=base_time,
        )
        _, p1_enc = self._create_encounter_direct(
            pat_code="PAT-M1-P1",
            name="Later P1",
            enc_code="ENC-M1-001",
            dept="Emergency Department (ED)",
            priority=PriorityLevel.P1,
            arrived_at=base_time + timedelta(minutes=15),
        )
        self._create_encounter_direct(
            pat_code="PAT-M1-P4",
            name="Low P4",
            enc_code="ENC-M1-004",
            dept="Emergency Department (ED)",
            priority=PriorityLevel.P4,
            arrived_at=base_time - timedelta(minutes=30),
        )
        self._create_encounter_direct(
            pat_code="PAT-M1-P3",
            name="Urgent P3",
            enc_code="ENC-M1-003",
            dept="Emergency Department (ED)",
            priority=PriorityLevel.P3,
            arrived_at=base_time - timedelta(minutes=5),
        )

        ordered = list_encounters(self.db, actor=self.admin)
        self.assertEqual([e.triage_priority for e in ordered], [PriorityLevel.P1, PriorityLevel.P2, PriorityLevel.P3, PriorityLevel.P4])

        # Dashboard summary matches exact same order
        dash = get_dashboard_summary(self.db)
        self.assertEqual([e.encounter_code for e in dash.patient_queue], [e.encounter_code for e in ordered])

        # HTTP API check
        self._login(self.admin.email)
        api_res = self.client.get("/api/v1/encounters")
        self.assertEqual(api_res.status_code, 200)
        self.assertEqual(api_res.json()[0]["triage_priority"], "P1")
        self.assertEqual(api_res.json()[1]["triage_priority"], "P2")

        # Priority change requires reason & writes PriorityChangeRecord
        no_reason = self.client.patch(
            f"/api/v1/encounters/{p1_enc.id}",
            json={"version": 1, "triage_priority": "P2"},
        )
        self.assertEqual(no_reason.status_code, 400)

        changed = self.client.patch(
            f"/api/v1/encounters/{p1_enc.id}",
            json={"version": 1, "triage_priority": "P2", "priority_reason": "Stabilized after intervention"},
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.json()["version"], 2)
        audit_rows = self.db.execute(select(PriorityChangeRecord)).scalars().all()
        self.assertEqual(len(audit_rows), 1)
        self.assertEqual(audit_rows[0].old_priority, PriorityLevel.P1)
        self.assertEqual(audit_rows[0].new_priority, PriorityLevel.P2)
        self.assertEqual(audit_rows[0].reason, "Stabilized after intervention")

    def test_med_02_same_priority_and_timestamp_sorted_by_encounter_id(self) -> None:
        same_ts = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
        # Insert B BEFORE A to prove ordering is not insertion order
        _, enc_b = self._create_encounter_direct(
            pat_code="PAT-M2-B",
            name="Patient B",
            enc_code="ENC-B",
            dept="Emergency Department (ED)",
            priority=PriorityLevel.P2,
            arrived_at=same_ts,
        )
        _, enc_a = self._create_encounter_direct(
            pat_code="PAT-M2-A",
            name="Patient A",
            enc_code="ENC-A",
            dept="Emergency Department (ED)",
            priority=PriorityLevel.P2,
            arrived_at=same_ts,
        )

        # 1. list_encounters()
        encs = list_encounters(self.db, actor=self.admin)
        self.assertEqual([e.encounter_code for e in encs], ["ENC-A", "ENC-B"])

        # 2. get_dashboard_summary()
        dash = get_dashboard_summary(self.db)
        self.assertEqual([e.encounter_code for e in dash.patient_queue], ["ENC-A", "ENC-B"])

        # 3. list_waiting_list()
        self.db.add_all([
            BedWaitingListEntry(
                encounter_id=enc_b.id,
                patient_id=enc_b.patient_id,
                required_department="Emergency Department (ED)",
                required_bed_type="Emergency",
                clinical_priority=PriorityLevel.P2,
                status=WaitingListStatus.WAITING,
                created_at=same_ts,
            ),
            BedWaitingListEntry(
                encounter_id=enc_a.id,
                patient_id=enc_a.patient_id,
                required_department="Emergency Department (ED)",
                required_bed_type="Emergency",
                clinical_priority=PriorityLevel.P2,
                status=WaitingListStatus.WAITING,
                created_at=same_ts,
            ),
        ])
        self.db.commit()
        wl = list_waiting_list(self.db)
        self.assertEqual([w.encounter_code for w in wl], ["ENC-A", "ENC-B"])

        # 4. list_patient_queue() (legacy EmergencyCase)
        self.db.add_all([
            EmergencyCase(
                case_code="CASE-B",
                priority=PriorityLevel.P2,
                complaint="Complaint B",
                zone="ED",
                status=CaseStatus.TRIAGED,
                assigned_role="Nurse",
                arrived_at=same_ts,
            ),
            EmergencyCase(
                case_code="CASE-A",
                priority=PriorityLevel.P2,
                complaint="Complaint A",
                zone="ED",
                status=CaseStatus.TRIAGED,
                assigned_role="Nurse",
                arrived_at=same_ts,
            ),
        ])
        self.db.commit()
        legacy = list_patient_queue(self.db)
        self.assertEqual([c.case_id for c in legacy], ["CASE-A", "CASE-B"])

    def test_med_08_optimistic_concurrency_returns_409_on_stale_version(self) -> None:
        _, enc = self._create_encounter_direct(
            pat_code="PAT-M8-1",
            name="Version Test",
            enc_code="ENC-M8-001",
            dept="Emergency Department (ED)",
            priority=PriorityLevel.P2,
            arrived_at=datetime.now(timezone.utc),
        )

        # User A reads version 1
        self._login(self.ed_doc.email)
        r_a = self.client.get(f"/api/v1/encounters/{enc.id}")
        self.assertEqual(r_a.status_code, 200)
        self.assertEqual(r_a.json()["version"], 1)

        # User B also reads version 1
        self._login(self.coord.email)
        r_b = self.client.get(f"/api/v1/encounters/{enc.id}")
        self.assertEqual(r_b.json()["version"], 1)

        # User A updates using version 1 -> succeeds, returns version 2
        self._login(self.ed_doc.email)
        upd_a = self.client.patch(
            f"/api/v1/encounters/{enc.id}",
            json={"version": 1, "chief_complaint": "Updated by User A"},
        )
        self.assertEqual(upd_a.status_code, 200)
        self.assertEqual(upd_a.json()["version"], 2)

        # User B submits stale update using version 1 -> HTTP 409 Conflict
        self._login(self.coord.email)
        upd_b = self.client.patch(
            f"/api/v1/encounters/{enc.id}",
            json={"version": 1, "chief_complaint": "Stale overwrite by User B"},
        )
        self.assertEqual(upd_b.status_code, 409)

        # Verify DB still holds User A's update at version 2
        self.db.expire_all()
        stored = self.db.execute(select(Encounter).where(Encounter.id == enc.id)).scalar_one()
        self.assertEqual(stored.version, 2)
        self.assertEqual(stored.chief_complaint, "Updated by User A")

    def test_med_10_department_scoped_authorization_blocks_cross_dept_reads(self) -> None:
        _, ed_enc = self._create_encounter_direct(
            pat_code="PAT-ED-SECRET",
            name="Confidential ED Patient",
            enc_code="ENC-ED-SEC",
            dept="Emergency Department (ED)",
            priority=PriorityLevel.P1,
            arrived_at=datetime.now(timezone.utc),
        )
        _, icu_enc = self._create_encounter_direct(
            pat_code="PAT-ICU-SECRET",
            name="Confidential ICU Patient",
            enc_code="ENC-ICU-SEC",
            dept="Intensive Care Unit (ICU)",
            priority=PriorityLevel.P2,
            arrived_at=datetime.now(timezone.utc),
        )

        # ICU physician CANNOT read ED encounter detail (403, zero patient details leaked)
        self._login(self.icu_doc.email)
        denied_detail = self.client.get(f"/api/v1/encounters/{ed_enc.id}")
        self.assertEqual(denied_detail.status_code, 403)
        self.assertNotIn("Confidential ED Patient", denied_detail.text)
        self.assertNotIn("PAT-ED-SECRET", denied_detail.text)

        # ICU physician explicitly querying ED department gets 403
        denied_list = self.client.get("/api/v1/encounters?department=Emergency Department (ED)")
        self.assertEqual(denied_list.status_code, 403)

        # Unfiltered /encounters, /patients, and /search expose ONLY ICU records
        own_list = self.client.get("/api/v1/encounters")
        self.assertEqual(own_list.status_code, 200)
        self.assertEqual([e["encounter_code"] for e in own_list.json()], ["ENC-ICU-SEC"])

        own_pats = self.client.get("/api/v1/patients")
        self.assertEqual(own_pats.status_code, 200)
        self.assertEqual([p["patient_code"] for p in own_pats.json()], ["PAT-ICU-SECRET"])

        search_ed = self.client.get("/api/v1/search?q=Confidential ED Patient")
        self.assertEqual(search_ed.status_code, 200)
        self.assertEqual(search_ed.json()["total"], 0)

        # Admin sees BOTH departments
        self._login(self.admin.email)
        self.assertEqual(self.client.get(f"/api/v1/encounters/{ed_enc.id}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/v1/encounters/{icu_enc.id}").status_code, 200)

    def test_med_11_supervisor_override_rejects_occupied_and_held_beds_and_audits(self) -> None:
        dept = Department(code="ED", name="Emergency Department (ED)", total_beds=2, occupied_beds=0)
        self.db.add(dept)
        self.db.flush()

        _, enc = self._create_encounter_direct(
            pat_code="PAT-M11",
            name="Occupied Bed Patient",
            enc_code="ENC-M11",
            dept="Emergency Department (ED)",
            priority=PriorityLevel.P1,
            arrived_at=datetime.now(timezone.utc),
        )
        occ_bed = Bed(
            bed_code="ED-OCC-1",
            department="Emergency Department (ED)",
            department_id=dept.id,
            bed_category="Emergency",
            bed_type="Trauma",
            floor_or_ward="Ground",
            status=BedStatus.OCCUPIED,
            current_encounter_id=enc.id,
        )
        held_bed = Bed(
            bed_code="ED-HLD-1",
            department="Emergency Department (ED)",
            department_id=dept.id,
            bed_category="Emergency",
            bed_type="Trauma",
            floor_or_ward="Ground",
            status=BedStatus.HELD,
        )
        avail_bed = Bed(
            bed_code="ED-AVL-1",
            department="Emergency Department (ED)",
            department_id=dept.id,
            bed_category="Emergency",
            bed_type="Trauma",
            floor_or_ward="Ground",
            status=BedStatus.AVAILABLE,
        )
        self.db.add_all([occ_bed, held_bed, avail_bed])
        self.db.commit()

        # Non-supervisor (Emergency Coordinator & Physician) blocked with 403
        self._login(self.coord.email)
        self.assertEqual(
            self.client.post(
                f"/api/v1/beds/{occ_bed.id}/override",
                json={"action": "set_available", "reason": "Trying unauthorized override"},
            ).status_code,
            403,
        )

        # Supervisor missing/blank reason rejected (422)
        self._login(self.admin.email)
        self.assertEqual(
            self.client.post(
                f"/api/v1/beds/{avail_bed.id}/override",
                json={"action": "set_maintenance", "reason": "   "},
            ).status_code,
            422,
        )

        # Supervisor override on OCCUPIED bed -> 409, assignment preserved, audit saved
        r_occ = self.client.post(
            f"/api/v1/beds/{occ_bed.id}/override",
            json={"action": "set_available", "reason": "Emergency override attempt on occupied bed"},
        )
        self.assertEqual(r_occ.status_code, 409)

        # Supervisor override on HELD bed -> 409, hold status preserved
        r_held = self.client.post(
            f"/api/v1/beds/{held_bed.id}/override",
            json={"action": "set_available", "reason": "Emergency override attempt on held bed"},
        )
        self.assertEqual(r_held.status_code, 409)

        # Supervisor override on AVAILABLE bed -> 200, applied & audited
        r_ok = self.client.post(
            f"/api/v1/beds/{avail_bed.id}/override",
            json={"action": "set_maintenance", "reason": "Scheduled oxygen line calibration"},
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["outcome"], "applied")

        self.db.expire_all()
        bed_check = self.db.execute(select(Bed).where(Bed.id == occ_bed.id)).scalar_one()
        self.assertEqual(bed_check.status, BedStatus.OCCUPIED)
        self.assertEqual(bed_check.current_encounter_id, enc.id)

        audits = self.db.execute(select(SupervisorOverrideAudit)).scalars().all()
        self.assertEqual(len(audits), 3)
        outcomes = sorted(a.outcome for a in audits)
        self.assertEqual(outcomes, ["applied", "rejected_occupied_or_held", "rejected_occupied_or_held"])
