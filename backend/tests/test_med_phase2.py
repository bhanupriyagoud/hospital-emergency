"""Phase 2 Acceptance Tests: MED-03 (atomic matching) and MED-05 (injectable clock hold expiry)."""

from datetime import datetime, timezone
import unittest
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.clock import FrozenClock, reset_clock, set_clock
from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import (
    Base,
    Bed,
    BedWaitingListEntry,
    Department,
    Encounter,
    EquipmentDevice,
    Patient,
    ResourceBundle,
    ResourceBundleItem,
    User,
)
from app.models.enums import (
    BedAllocationStatus,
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


class MedPhase2BundleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.frozen = FrozenClock(datetime(2026, 12, 24, 11, 0, 0, tzinfo=timezone.utc))
        set_clock(self.frozen)

        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.SessionLocal()

        self.coord = self._make_user(
            "STF-CRD-1", "coord_p2", "coord.p2@hospital.local", HospitalRole.EMERGENCY_COORDINATOR, "Intensive Care Unit (ICU)"
        )
        self.nurse_low = self._make_user(
            "STF-ICU-001", "nurse_001", "nurse1@hospital.local", HospitalRole.TRIAGE_NURSE, "Intensive Care Unit (ICU)"
        )
        self.nurse_high = self._make_user(
            "STF-ICU-002", "nurse_002", "nurse2@hospital.local", HospitalRole.TRIAGE_NURSE, "Intensive Care Unit (ICU)"
        )

        dept = Department(code="ICU", name="Intensive Care Unit (ICU)", total_beds=2, occupied_beds=0)
        self.db.add(dept)
        self.db.flush()

        # Intentionally insert higher codes first to prove lowest-ID deterministic selection.
        self.bed_2 = Bed(bed_code="ICU-002", department="Intensive Care Unit (ICU)", department_id=dept.id, bed_category="Critical Care", bed_type="Ventilator ICU", floor_or_ward="F2", status=BedStatus.AVAILABLE)
        self.bed_1 = Bed(bed_code="ICU-001", department="Intensive Care Unit (ICU)", department_id=dept.id, bed_category="Critical Care", bed_type="Ventilator ICU", floor_or_ward="F2", status=BedStatus.AVAILABLE)
        self.vent_2 = EquipmentDevice(equipment_code="VENT-002", name="Ventilator 2", category="Ventilators", equipment_type="ICU", department="Intensive Care Unit (ICU)", location="Bay 2", status=EquipmentStatus.AVAILABLE)
        self.vent_1 = EquipmentDevice(equipment_code="VENT-001", name="Ventilator 1", category="Ventilators", equipment_type="ICU", department="Intensive Care Unit (ICU)", location="Bay 1", status=EquipmentStatus.AVAILABLE)
        self.db.add_all([self.bed_2, self.bed_1, self.vent_2, self.vent_1])
        self.db.commit()

        self.enc_1 = self._make_encounter("PAT-P2-1", "ENC-P2-1", "Intensive Care Unit (ICU)")
        self.enc_2 = self._make_encounter("PAT-P2-2", "ENC-P2-2", "Intensive Care Unit (ICU)")

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)
        login = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": self.coord.email, "password": "StrongPass!123", "remember_me": False},
        )
        self.assertEqual(login.status_code, 200)

    def tearDown(self) -> None:
        reset_clock()
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def _make_user(self, code: str, username: str, email: str, role: HospitalRole, dept: str) -> User:
        u = User(
            staff_code=code,
            username=username,
            email=email,
            full_name=f"Staff {username}",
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

    def _make_encounter(self, pat_code: str, enc_code: str, dept: str) -> Encounter:
        p = Patient(
            patient_code=pat_code,
            full_name=f"Patient {pat_code}",
            age=50,
            gender=Gender.MALE,
            contact_number="9876543210",
            address="1 Hospital Way",
            registered_at=self.frozen.now(),
        )
        self.db.add(p)
        self.db.flush()
        e = Encounter(
            encounter_code=enc_code,
            patient_id=p.id,
            department=dept,
            arrived_at=self.frozen.now(),
            status=CaseStatus.TRIAGED,
            triage_priority=PriorityLevel.P1,
            version=1,
        )
        self.db.add(e)
        self.db.commit()
        self.db.refresh(e)
        return e

    def test_med_03_atomic_bundle_matching_and_no_partial_holds(self) -> None:
        # 1. Bed & nurse available, BUT equipment unavailable -> reject, NO resource held, patient waiting
        self.vent_1.status = EquipmentStatus.UNDER_MAINTENANCE
        self.vent_2.status = EquipmentStatus.UNDER_MAINTENANCE
        self.db.commit()

        fail_eq = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(self.enc_1.id),
                "require_bed": True,
                "bed_category": "Critical Care",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
            },
        )
        self.assertEqual(fail_eq.status_code, 409)
        self.db.expire_all()
        self.assertEqual(self.db.execute(select(Bed).where(Bed.id == self.bed_1.id)).scalar_one().status, BedStatus.AVAILABLE)
        self.assertEqual(len(self.db.execute(select(ResourceBundleItem).where(ResourceBundleItem.is_active.is_(True))).scalars().all()), 0)
        self.assertIsNotNone(self.db.execute(select(BedWaitingListEntry).where(BedWaitingListEntry.encounter_id == self.enc_1.id)).scalar_one_or_none())

        # 2. Restore equipment, BUT staff qualification mismatch (no physician in ICU) -> no resource held
        self.vent_1.status = EquipmentStatus.AVAILABLE
        self.vent_2.status = EquipmentStatus.AVAILABLE
        self.db.commit()

        fail_qual = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(self.enc_1.id),
                "require_bed": True,
                "bed_category": "Critical Care",
                "equipment_categories": ["Ventilators"],
                "staff_role": "physician",
            },
        )
        self.assertEqual(fail_qual.status_code, 409)
        self.db.expire_all()
        self.assertEqual(self.db.execute(select(Bed).where(Bed.id == self.bed_1.id)).scalar_one().status, BedStatus.AVAILABLE)
        self.assertEqual(self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.vent_1.id)).scalar_one().status, EquipmentStatus.AVAILABLE)

        # 3. Nurses exist, BUT both are OFF_DUTY -> no resource held
        self.nurse_low.availability_status = StaffAvailabilityStatus.OFF_DUTY
        self.nurse_high.availability_status = StaffAvailabilityStatus.OFF_DUTY
        self.db.commit()
        fail_avail = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(self.enc_1.id),
                "require_bed": True,
                "bed_category": "Critical Care",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
            },
        )
        self.assertEqual(fail_avail.status_code, 409)
        self.assertEqual(len(self.db.execute(select(ResourceBundleItem).where(ResourceBundleItem.is_active.is_(True))).scalars().all()), 0)

        # 4. Restore staff -> hold succeeds and picks LOWEST resource IDs (ICU-001, VENT-001, STF-ICU-001)
        self.nurse_low.availability_status = StaffAvailabilityStatus.ON_DUTY
        self.nurse_high.availability_status = StaffAvailabilityStatus.ON_DUTY
        self.db.commit()

        ok = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(self.enc_1.id),
                "require_bed": True,
                "bed_category": "Critical Care",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
                "hold_minutes": 10,
            },
        )
        self.assertEqual(ok.status_code, 201, ok.text)
        body = ok.json()
        self.assertEqual(body["status"], "held")
        picked = {i["resource_type"]: i["resource_code"] for i in body["items"]}
        self.assertEqual(picked, {"bed": "ICU-001", "equipment": "VENT-001", "staff": "STF-ICU-001"})

    def test_med_05_injectable_clock_expiry_rejects_stale_confirmation_and_releases(self) -> None:
        # Hold bundle at 11:00 with 10-minute expiry (expires at 11:10)
        hold_res = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(self.enc_1.id),
                "require_bed": True,
                "bed_category": "Critical Care",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
                "hold_minutes": 10,
            },
        )
        self.assertEqual(hold_res.status_code, 201)
        bundle_id = hold_res.json()["id"]

        # Advance injectable clock past expiry (11:11)
        self.frozen.advance(minutes=11)

        # Stale confirmation MUST return HTTP 409, mark EXPIRED, and release ALL 3 resources
        stale_confirm = self.client.post(f"/api/v1/resource-bundles/{bundle_id}/confirm")
        self.assertEqual(stale_confirm.status_code, 409)

        self.db.expire_all()
        bundle_uuid = uuid.UUID(bundle_id)
        bundle_row = self.db.execute(select(ResourceBundle).where(ResourceBundle.id == bundle_uuid)).scalar_one()
        self.assertEqual(bundle_row.status, ResourceHoldStatus.EXPIRED)
        self.assertIsNotNone(bundle_row.expired_at)

        # All items released & all resources AVAILABLE again
        active_items = self.db.execute(select(ResourceBundleItem).where(ResourceBundleItem.bundle_id == bundle_uuid, ResourceBundleItem.is_active.is_(True))).scalars().all()
        self.assertEqual(len(active_items), 0)
        self.assertEqual(self.db.execute(select(Bed).where(Bed.id == self.bed_1.id)).scalar_one().status, BedStatus.AVAILABLE)
        self.assertEqual(self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.vent_1.id)).scalar_one().status, EquipmentStatus.AVAILABLE)

        # Patient remains eligible (AWAITING_BED) and CAN be re-allocated when re-requested!
        enc_row = self.db.execute(select(Encounter).where(Encounter.id == self.enc_1.id)).scalar_one()
        self.assertEqual(enc_row.bed_allocation_status, BedAllocationStatus.AWAITING_BED)

        re_hold = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(self.enc_1.id),
                "require_bed": True,
                "bed_category": "Critical Care",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
                "hold_minutes": 10,
            },
        )
        self.assertEqual(re_hold.status_code, 201)

        # Confirming BEFORE expiry succeeds atomically!
        self.frozen.advance(minutes=2)
        confirm_ok = self.client.post(f"/api/v1/resource-bundles/{re_hold.json()['id']}/confirm")
        self.assertEqual(confirm_ok.status_code, 200)
        self.assertEqual(confirm_ok.json()["status"], "confirmed")

        self.db.expire_all()
        self.assertEqual(self.db.execute(select(Bed).where(Bed.id == self.bed_1.id)).scalar_one().status, BedStatus.OCCUPIED)
        self.assertEqual(self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.vent_1.id)).scalar_one().status, EquipmentStatus.IN_USE)

    def test_equipment_allocation_is_strictly_department_scoped(self) -> None:
        ed_dept_name = "Emergency Department (ED)"
        ed_dept = Department(code="ED", name=ed_dept_name, total_beds=1, occupied_beds=0)
        self.db.add(ed_dept)
        self.db.flush()

        ed_bed = Bed(
            bed_code="ED-001", department=ed_dept_name, department_id=ed_dept.id,
            bed_category="Emergency", bed_type="Trauma", floor_or_ward="F1", status=BedStatus.AVAILABLE,
        )
        # Deliberately give ED device a higher code than ICU ("VENT-001", "VENT-002")
        # and add an even lower code ("AA-ICU-VENT-000") inside ICU to prove scoping beats global code order.
        icu_low_vent = EquipmentDevice(
            equipment_code="AA-ICU-VENT-000", name="ICU Lowest Code Vent", category="Ventilators",
            equipment_type="ICU", department="Intensive Care Unit (ICU)", location="ICU Bay 0",
            status=EquipmentStatus.AVAILABLE,
        )
        ed_vent_2 = EquipmentDevice(
            equipment_code="ED-VENT-002", name="ED Vent 2", category="Ventilators",
            equipment_type="ED", department=ed_dept_name, location="ED Bay 2",
            status=EquipmentStatus.AVAILABLE,
        )
        ed_vent_1 = EquipmentDevice(
            equipment_code="ED-VENT-001", name="ED Vent 1", category="Ventilators",
            equipment_type="ED", department=ed_dept_name, location="ED Bay 1",
            status=EquipmentStatus.AVAILABLE,
        )
        self.db.add_all([ed_bed, icu_low_vent, ed_vent_2, ed_vent_1])
        self.db.commit()

        ed_nurse = self._make_user(
            "STF-ED-001", "ed_nurse_sc", "ed.nurse.sc@hospital.local", HospitalRole.TRIAGE_NURSE, ed_dept_name
        )
        ed_enc = self._make_encounter("PAT-ED-SC1", "ENC-ED-SC1", ed_dept_name)
        ed_enc_2 = self._make_encounter("PAT-ED-SC2", "ENC-ED-SC2", ed_dept_name)

        # 1. ED encounter MUST select ED-VENT-001 (NOT AA-ICU-VENT-000 and NOT ED-VENT-002)
        ed_hold = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(ed_enc.id),
                "require_bed": True,
                "bed_category": "Emergency",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
                "hold_minutes": 10,
            },
        )
        self.assertEqual(ed_hold.status_code, 201, ed_hold.text)
        ed_picked = {i["resource_type"]: i["resource_code"] for i in ed_hold.json()["items"]}
        self.assertEqual(
            ed_picked,
            {"bed": "ED-001", "equipment": "ED-VENT-001", "staff": ed_nurse.staff_code},
        )

        # 2. ICU encounter MUST select ICU equipment (AA-ICU-VENT-000) and ICU bed/staff
        icu_hold = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(self.enc_1.id),
                "require_bed": True,
                "bed_category": "Critical Care",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
                "hold_minutes": 10,
            },
        )
        self.assertEqual(icu_hold.status_code, 201, icu_hold.text)
        icu_picked = {i["resource_type"]: i["resource_code"] for i in icu_hold.json()["items"]}
        self.assertEqual(
            icu_picked,
            {"bed": "ICU-001", "equipment": "AA-ICU-VENT-000", "staff": "STF-ICU-001"},
        )

        # 3 & 4. Release ED hold, mark BOTH ED ventilators unavailable while ICU ventilators remain AVAILABLE.
        #        ED allocation MUST FAIL with 409 and MUST NOT reserve ICU equipment!
        cancel_ed = self.client.post(f"/api/v1/resource-bundles/{ed_hold.json()['id']}/cancel")
        self.assertEqual(cancel_ed.status_code, 200)
        self.db.expire_all()
        ed_vent_1_row = self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == ed_vent_1.id)).scalar_one()
        ed_vent_2_row = self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == ed_vent_2.id)).scalar_one()
        ed_vent_1_row.status = EquipmentStatus.UNDER_MAINTENANCE
        ed_vent_2_row.status = EquipmentStatus.UNDER_MAINTENANCE
        self.db.commit()

        fail_ed = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(ed_enc_2.id),
                "require_bed": True,
                "bed_category": "Emergency",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
                "hold_minutes": 10,
            },
        )
        self.assertEqual(fail_ed.status_code, 409)
        self.assertIn(ed_dept_name.lower(), fail_ed.json()["detail"].lower())

        # 5. Verify ED bed, ED nurse, AND ICU remaining ventilators remain completely unreserved!
        self.db.expire_all()
        self.assertEqual(
            self.db.execute(select(Bed).where(Bed.id == ed_bed.id)).scalar_one().status,
            BedStatus.AVAILABLE,
        )
        self.assertEqual(
            self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.vent_1.id)).scalar_one().status,
            EquipmentStatus.AVAILABLE,
        )
        ed_active_items = self.db.execute(
            select(ResourceBundleItem).where(
                ResourceBundleItem.resource_id.in_([ed_bed.id, ed_nurse.id, self.vent_1.id, self.vent_2.id]),
                ResourceBundleItem.is_active.is_(True),
            )
        ).scalars().all()
        self.assertEqual(len(ed_active_items), 0)

        # Case-insensitive department matching works (lowercase "emergency department (ed)")
        ed_vent_1_row.status = EquipmentStatus.AVAILABLE
        ed_enc_2_row = self.db.execute(select(Encounter).where(Encounter.id == ed_enc_2.id)).scalar_one()
        ed_enc_2_row.department = ed_dept_name.lower()
        self.db.commit()

        ci_hold = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(ed_enc_2.id),
                "require_bed": True,
                "bed_category": "Emergency",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
                "hold_minutes": 10,
            },
        )
        self.assertEqual(ci_hold.status_code, 201, ci_hold.text)
        self.assertEqual(
            {i["resource_type"]: i["resource_code"] for i in ci_hold.json()["items"]}["equipment"],
            "ED-VENT-001",
        )
