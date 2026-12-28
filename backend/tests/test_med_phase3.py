"""Phase 3 Acceptance Tests: MED-06 (failed transfer preserves source) and MED-07 (atomic transfer)."""

from datetime import datetime, timezone
import unittest
from unittest.mock import patch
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
    BedAllocationHistory,
    Department,
    Encounter,
    EquipmentDevice,
    OperationalActivity,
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


class MedPhase3TransferTests(unittest.TestCase):
    SRC_DEPT = "Emergency Department (ED)"
    DST_DEPT = "Intensive Care Unit (ICU)"
    OTHER_DEPT = "Cardiac Care Unit (CCU)"

    def setUp(self) -> None:
        self.frozen = FrozenClock(datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc))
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
            "STF-CRD-T1", "coord_p3", "coord.p3@hospital.local", HospitalRole.EMERGENCY_COORDINATOR, None
        )
        self.supply = self._make_user(
            "STF-SUP-T1", "supply_p3", "supply.p3@hospital.local", HospitalRole.SUPPLY_MANAGER, self.SRC_DEPT
        )
        self.ccu_nurse = self._make_user(
            "STF-CCU-001", "ccu_nurse", "ccu.nurse@hospital.local", HospitalRole.TRIAGE_NURSE, self.OTHER_DEPT
        )
        self.src_nurse = self._make_user(
            "STF-ED-001", "ed_nurse", "ed.nurse@hospital.local", HospitalRole.TRIAGE_NURSE, self.SRC_DEPT
        )
        self.dst_nurse = self._make_user(
            "STF-ICU-001", "icu_nurse", "icu.nurse@hospital.local", HospitalRole.TRIAGE_NURSE, self.DST_DEPT
        )

        d_src = Department(code="ED", name=self.SRC_DEPT, total_beds=1, occupied_beds=0)
        d_dst = Department(code="ICU", name=self.DST_DEPT, total_beds=1, occupied_beds=0)
        d_other = Department(code="CCU", name=self.OTHER_DEPT, total_beds=0, occupied_beds=0)
        self.db.add_all([d_src, d_dst, d_other])
        self.db.flush()

        self.src_bed = Bed(
            bed_code="ED-001", department=self.SRC_DEPT, department_id=d_src.id,
            bed_category="Emergency", bed_type="Trauma", floor_or_ward="F1", status=BedStatus.AVAILABLE,
        )
        self.dst_bed = Bed(
            bed_code="ICU-001", department=self.DST_DEPT, department_id=d_dst.id,
            bed_category="Critical Care", bed_type="Ventilator ICU", floor_or_ward="F2", status=BedStatus.AVAILABLE,
        )
        self.src_vent = EquipmentDevice(
            equipment_code="ED-VENT-001", name="ED Ventilator", category="Ventilators",
            equipment_type="Portable", department=self.SRC_DEPT, location="Bay 1", status=EquipmentStatus.AVAILABLE,
        )
        self.dst_vent = EquipmentDevice(
            equipment_code="ICU-VENT-001", name="ICU Ventilator", category="Ventilators",
            equipment_type="ICU", department=self.DST_DEPT, location="ICU Bay 1", status=EquipmentStatus.AVAILABLE,
        )
        self.db.add_all([self.src_bed, self.dst_bed, self.src_vent, self.dst_vent])
        self.db.commit()

        p = Patient(
            patient_code="PAT-P3-001", full_name="Transfer Patient", age=48,
            gender=Gender.MALE, contact_number="9876543210", address="1 Hospital Rd",
            registered_at=self.frozen.now(),
        )
        self.db.add(p)
        self.db.flush()
        self.enc = Encounter(
            encounter_code="ENC-P3-001", patient_id=p.id, department=self.SRC_DEPT,
            department_id=d_src.id, arrived_at=self.frozen.now(), status=CaseStatus.TRIAGED,
            triage_priority=PriorityLevel.P1, version=1,
        )
        self.db.add(self.enc)
        self.db.commit()
        self.db.refresh(self.enc)

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)
        self._login(self.coord.email)

        # Establish confirmed source bundle assignment via existing Phase 2 APIs
        hold = self.client.post(
            "/api/v1/resource-bundles/hold",
            json={
                "encounter_id": str(self.enc.id),
                "require_bed": True,
                "bed_category": "Emergency",
                "equipment_categories": ["Ventilators"],
                "staff_role": "triage_nurse",
                "hold_minutes": 10,
            },
        )
        self.assertEqual(hold.status_code, 201, hold.text)
        self.src_bundle_id = uuid.UUID(hold.json()["id"])
        confirm = self.client.post(f"/api/v1/resource-bundles/{self.src_bundle_id}/confirm")
        self.assertEqual(confirm.status_code, 200, confirm.text)

    def tearDown(self) -> None:
        reset_clock()
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def _login(self, email: str) -> None:
        res = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": email, "password": "StrongPass!123", "remember_me": False},
        )
        self.assertEqual(res.status_code, 200, res.text)

    def _make_user(self, code: str, username: str, email: str, role: HospitalRole, dept: str | None) -> User:
        u = User(
            staff_code=code, username=username, email=email, full_name=f"Staff {username}",
            role=role, department=dept, approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.ON_DUTY,
            password_hash=hash_password("StrongPass!123"), is_active=True,
        )
        self.db.add(u)
        self.db.commit()
        self.db.refresh(u)
        return u

    def _assert_source_preserved(self) -> None:
        self.db.expire_all()
        enc = self.db.execute(select(Encounter).where(Encounter.id == self.enc.id)).scalar_one()
        src_bed = self.db.execute(select(Bed).where(Bed.id == self.src_bed.id)).scalar_one()
        src_vent = self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.src_vent.id)).scalar_one()
        src_bundle = self.db.execute(select(ResourceBundle).where(ResourceBundle.id == self.src_bundle_id)).scalar_one()
        active_src_items = self.db.execute(
            select(ResourceBundleItem).where(
                ResourceBundleItem.bundle_id == self.src_bundle_id,
                ResourceBundleItem.is_active.is_(True),
            )
        ).scalars().all()
        self.assertEqual(enc.department, self.SRC_DEPT)
        self.assertEqual(enc.assigned_bed_id, self.src_bed.id)
        self.assertEqual(src_bed.status, BedStatus.OCCUPIED)
        self.assertEqual(src_bed.current_encounter_id, self.enc.id)
        self.assertEqual(src_vent.status, EquipmentStatus.IN_USE)
        self.assertEqual(src_bundle.status, ResourceHoldStatus.CONFIRMED)
        self.assertEqual(len(active_src_items), 3)

    def test_med_06_failed_transfers_preserve_source_assignment_and_audit(self) -> None:
        # Scenario 1: Destination bed unavailable
        self.dst_bed.status = BedStatus.MAINTENANCE
        self.db.commit()

        res_bed = self.client.post(
            "/api/v1/transfers/execute",
            json={
                "encounter_id": str(self.enc.id),
                "destination_department": self.DST_DEPT,
                "reason": "Escalate to ICU ventilator care",
                "destination_bed_category": "Critical Care",
                "destination_equipment_categories": ["Ventilators"],
                "destination_staff_role": "triage_nurse",
            },
        )
        self.assertEqual(res_bed.status_code, 409)
        self.assertIn("bed", res_bed.json()["detail"].lower())
        self._assert_source_preserved()
        self.assertEqual(self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.dst_vent.id)).scalar_one().status, EquipmentStatus.AVAILABLE)

        # Scenario 2: Restore bed, make destination equipment unavailable
        self.dst_bed.status = BedStatus.AVAILABLE
        self.dst_vent.status = EquipmentStatus.UNDER_MAINTENANCE
        self.db.commit()

        res_eq = self.client.post(
            "/api/v1/transfers/execute",
            json={
                "encounter_id": str(self.enc.id),
                "destination_department": self.DST_DEPT,
                "reason": "Escalate to ICU ventilator care",
                "destination_bed_category": "Critical Care",
                "destination_equipment_categories": ["Ventilators"],
                "destination_staff_role": "triage_nurse",
            },
        )
        self.assertEqual(res_eq.status_code, 409)
        self.assertIn("equipment", res_eq.json()["detail"].lower())
        self._assert_source_preserved()
        self.assertEqual(self.db.execute(select(Bed).where(Bed.id == self.dst_bed.id)).scalar_one().status, BedStatus.AVAILABLE)

        # Scenario 3: Restore equipment, make destination qualified staff unavailable
        self.dst_vent.status = EquipmentStatus.AVAILABLE
        self.dst_nurse.availability_status = StaffAvailabilityStatus.OFF_DUTY
        self.db.commit()

        res_staff = self.client.post(
            "/api/v1/transfers/execute",
            json={
                "encounter_id": str(self.enc.id),
                "destination_department": self.DST_DEPT,
                "reason": "Escalate to ICU ventilator care",
                "destination_bed_category": "Critical Care",
                "destination_equipment_categories": ["Ventilators"],
                "destination_staff_role": "triage_nurse",
            },
        )
        self.assertEqual(res_staff.status_code, 409)
        self.assertIn("triage nurse", res_staff.json()["detail"].lower())
        self._assert_source_preserved()
        self.assertEqual(self.db.execute(select(Bed).where(Bed.id == self.dst_bed.id)).scalar_one().status, BedStatus.AVAILABLE)
        self.assertEqual(self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.dst_vent.id)).scalar_one().status, EquipmentStatus.AVAILABLE)

        # Verify zero destination bundles created & 3 FAILED transfer audits logged
        bundles = self.db.execute(select(ResourceBundle)).scalars().all()
        self.assertEqual(len(bundles), 1)
        failed_trs = self.db.execute(
            select(PatientTransfer).where(PatientTransfer.status == TransferStatus.FAILED)
        ).scalars().all()
        self.assertEqual(len(failed_trs), 3)
        for tr in failed_trs:
            self.assertEqual(tr.from_unit, self.SRC_DEPT)
            self.assertEqual(tr.to_unit, self.DST_DEPT)
            self.assertEqual(tr.source_bed_code, "ED-001")
            self.assertIsNotNone(tr.failure_reason)
            self.assertIsNotNone(tr.failed_at)

        fail_hist = self.db.execute(
            select(BedAllocationHistory).where(BedAllocationHistory.action == "transfer_failed")
        ).scalars().all()
        self.assertEqual(len(fail_hist), 3)

        # Verify history endpoint returns failed transfers
        hist_api = self.client.get("/api/v1/transfers/history?status=failed")
        self.assertEqual(hist_api.status_code, 200)
        self.assertEqual(len(hist_api.json()), 3)

    def test_med_07_successful_atomic_transfer_and_rollback_on_injected_error(self) -> None:
        # First inject a failure mid-transaction -> EVERYTHING MUST roll back cleanly!
        with patch("app.services.transfers._write_completion_audit", side_effect=RuntimeError("Injected DB failure")):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    "/api/v1/transfers/execute",
                    json={
                        "encounter_id": str(self.enc.id),
                        "destination_department": self.DST_DEPT,
                        "reason": "Escalate to ICU ventilator care",
                        "destination_bed_category": "Critical Care",
                        "destination_equipment_categories": ["Ventilators"],
                        "destination_staff_role": "triage_nurse",
                    },
                )

        self._assert_source_preserved()
        self.assertEqual(self.db.execute(select(Bed).where(Bed.id == self.dst_bed.id)).scalar_one().status, BedStatus.AVAILABLE)
        self.assertEqual(self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.dst_vent.id)).scalar_one().status, EquipmentStatus.AVAILABLE)
        self.assertEqual(len(self.db.execute(select(PatientTransfer)).scalars().all()), 0)
        self.assertEqual(len(self.db.execute(select(ResourceBundle)).scalars().all()), 1)

        # Now execute transfer without injected fault -> atomic swap succeeds!
        ok = self.client.post(
            "/api/v1/transfers/execute",
            json={
                "encounter_id": str(self.enc.id),
                "destination_department": self.DST_DEPT,
                "reason": "Escalate to ICU ventilator care",
                "destination_bed_category": "Critical Care",
                "destination_equipment_categories": ["Ventilators"],
                "destination_staff_role": "triage_nurse",
            },
        )
        self.assertEqual(ok.status_code, 201, ok.text)
        body = ok.json()
        self.assertEqual(body["status"], "completed")
        self.assertEqual(body["source_bed_code"], "ED-001")
        self.assertEqual(body["destination_bed_code"], "ICU-001")
        self.assertEqual(sorted(body["assigned_resources"]), ["ICU-001", "ICU-VENT-001", "STF-ICU-001"])
        self.assertEqual(sorted(body["released_resources"]), ["ED-001", "ED-VENT-001", "STF-ED-001"])
        self.assertIsNotNone(body["completed_at"])

        # Verify database state after single atomic commit
        self.db.expire_all()
        enc = self.db.execute(select(Encounter).where(Encounter.id == self.enc.id)).scalar_one()
        self.assertEqual(enc.department, self.DST_DEPT)
        self.assertEqual(enc.assigned_bed_id, self.dst_bed.id)
        self.assertEqual(enc.version, 2)

        src_bed = self.db.execute(select(Bed).where(Bed.id == self.src_bed.id)).scalar_one()
        dst_bed = self.db.execute(select(Bed).where(Bed.id == self.dst_bed.id)).scalar_one()
        src_vent = self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.src_vent.id)).scalar_one()
        dst_vent = self.db.execute(select(EquipmentDevice).where(EquipmentDevice.id == self.dst_vent.id)).scalar_one()
        self.assertEqual(src_bed.status, BedStatus.AVAILABLE)
        self.assertIsNone(src_bed.current_encounter_id)
        self.assertEqual(dst_bed.status, BedStatus.OCCUPIED)
        self.assertEqual(dst_bed.current_encounter_id, self.enc.id)
        self.assertEqual(src_vent.status, EquipmentStatus.AVAILABLE)
        self.assertEqual(dst_vent.status, EquipmentStatus.IN_USE)

        src_bundle = self.db.execute(select(ResourceBundle).where(ResourceBundle.id == self.src_bundle_id)).scalar_one()
        dst_bundle = self.db.execute(select(ResourceBundle).where(ResourceBundle.id == uuid.UUID(body["destination_bundle_id"]))).scalar_one()
        self.assertEqual(src_bundle.status, ResourceHoldStatus.CANCELLED)
        self.assertEqual(dst_bundle.status, ResourceHoldStatus.CONFIRMED)
        self.assertEqual(len(self.db.execute(select(ResourceBundleItem).where(ResourceBundleItem.bundle_id == self.src_bundle_id, ResourceBundleItem.is_active.is_(True))).scalars().all()), 0)
        self.assertEqual(len(self.db.execute(select(ResourceBundleItem).where(ResourceBundleItem.bundle_id == dst_bundle.id, ResourceBundleItem.is_active.is_(True))).scalars().all()), 3)

        # Detail endpoint + history + operational audit
        detail = self.client.get(f"/api/v1/transfers/{body['id']}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["status"], "completed")
        acts = self.db.execute(select(OperationalActivity).where(OperationalActivity.category == "Transfer")).scalars().all()
        self.assertGreaterEqual(len(acts), 1)

        # Cross-department nurse (CCU) cannot view ED -> ICU transfer
        self._login(self.ccu_nurse.email)
        cross = self.client.get(f"/api/v1/transfers/{body['id']}")
        self.assertEqual(cross.status_code, 403)

        # Supply manager cannot execute transfer
        self._login(self.supply.email)
        unauth = self.client.post(
            "/api/v1/transfers/execute",
            json={
                "encounter_id": str(self.enc.id),
                "destination_department": self.SRC_DEPT,
                "reason": "Unauthorized attempt",
            },
        )
        self.assertEqual(unauth.status_code, 403)
