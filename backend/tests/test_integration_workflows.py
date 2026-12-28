"""Cross-module end-to-end integration tests for Workflows A, B, C, and D."""

import unittest
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, Bed, Encounter, OperationalActivity, User
from app.models.enums import (
    BedAllocationStatus,
    BedHoldStatus,
    BedStatus,
    CaseStatus,
    EquipmentRequestStatus,
    EquipmentStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.schemas.auth import RegisterRequest
from app.schemas.bed import BedCreateRequest, BedHoldCreateRequest, DepartmentCreateRequest
from app.schemas.equipment import EquipmentDeviceCreateRequest
from app.schemas.equipment_requests import (
    EquipmentConditionReturnPayload,
    EquipmentRequestAssignPayload,
    EquipmentRequestCreatePayload,
    EquipmentRequestReviewPayload,
)
from app.schemas.patient import PatientEncounterCreateRequest
from app.schemas.staff import StaffUpdateRequest
from app.services.auth import register_user
from app.services.beds import (
    confirm_bed_hold,
    create_bed,
    create_department,
    place_bed_hold,
    request_bed_availability,
)
from app.services.dashboard import get_dashboard_summary, list_staff
from app.services.equipment import create_device
from app.services.equipment_requests import (
    approve_equipment_request,
    assign_device_for_request,
    create_equipment_request,
    get_category_availability,
    return_device_with_condition,
)
from app.services.patient import register_patient_and_encounter
from app.services.staff import approve_staff, list_staff_roster, update_staff_assignment


class EndToEndWorkflowIntegrationTests(unittest.TestCase):
    """Verify Workflows A, B, C, and D across auth, profile, staff, patients, beds, and equipment."""

    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.SessionLocal()

        self.admin = User(
            staff_code="STF-2026-ADM1",
            username="admin_e2e",
            email="admin.e2e@hospital.local",
            full_name="Chief Hospital Admin",
            role=HospitalRole.ADMINISTRATOR,
            department="Administration",
            approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.ON_DUTY,
            password_hash=hash_password("AdminPass!123"),
            is_active=True,
        )
        self.db.add(self.admin)
        self.db.commit()
        self.db.refresh(self.admin)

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

    def test_workflow_a_intake_bed_check_hold_confirm_db(self) -> None:
        create_department(
            self.db,
            DepartmentCreateRequest(code="ED", name="Emergency Department (ED)"),
            actor=self.admin,
        )
        bed = create_bed(
            self.db,
            BedCreateRequest(
                bed_code="ED-101",
                department="Emergency Department (ED)",
                bed_category="Emergency",
                bed_type="Trauma Bay",
                floor_or_ward="Ground Floor",
            ),
            actor=self.admin,
        )

        intake = register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name="Kavita Sharma",
                age=42,
                gender=Gender.FEMALE,
                contact_number="9876543210",
                address="12 Station Road",
                department="Emergency Department (ED)",
                triage_priority=PriorityLevel.P1,
                status=CaseStatus.TRIAGED,
            ),
            actor=self.admin,
        )

        availability = request_bed_availability(self.db, intake.encounter.id, self.admin)
        self.assertEqual(availability.bed_allocation_status, BedAllocationStatus.AWAITING_BED)
        self.assertTrue(any(b.id == bed.id for b in availability.available_beds))

        hold = place_bed_hold(
            self.db,
            intake.encounter.id,
            BedHoldCreateRequest(bed_id=bed.id, hold_minutes=10),
            self.admin,
        )
        confirmed = confirm_bed_hold(self.db, hold.id, self.admin)
        self.assertEqual(confirmed.status, BedHoldStatus.CONFIRMED)

        encounter_db = self.db.execute(
            select(Encounter).where(Encounter.id == intake.encounter.id)
        ).scalar_one()
        self.assertEqual(encounter_db.bed_allocation_status, BedAllocationStatus.ASSIGNED)

        bed_db = self.db.execute(select(Bed).where(Bed.id == bed.id)).scalar_one()
        self.assertEqual(bed_db.status, BedStatus.OCCUPIED)
        self.assertEqual(bed_db.current_encounter_id, intake.encounter.id)

        summary = get_dashboard_summary(self.db)
        self.assertEqual(summary.kpis.occupied_beds, 1)
        self.assertEqual(summary.kpis.available_beds, 0)

    def test_workflow_b_patient_equipment_request_approve_assign_return(self) -> None:
        staff = register_user(
            self.db,
            RegisterRequest(
                full_name="Dr. Arjun Patel",
                email="arjun.e2e@hospital.local",
                role=HospitalRole.PHYSICIAN,
                password="StrongPassword!123",
            ),
        )
        device = create_device(
            self.db,
            EquipmentDeviceCreateRequest(
                equipment_code="VENT-E2E-1",
                name="Portable Ventilator E2E",
                category="Ventilators",
                equipment_type="Mechanical Ventilator",
                department="Emergency Department (ED)",
                location="ED Bay 2",
            ),
            self.admin,
        )
        intake = register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name="Rohan Desai",
                age=61,
                gender=Gender.MALE,
                contact_number="9123456789",
                address="88 Lake View",
                department="Emergency Department (ED)",
                triage_priority=PriorityLevel.P1,
                status=CaseStatus.TRIAGED,
            ),
            actor=staff,
        )

        before = get_category_availability(self.db, "Ventilator")
        self.assertEqual(before.available_quantity, 1)

        req = create_equipment_request(
            self.db,
            EquipmentRequestCreatePayload(
                category="Ventilator",
                requested_quantity=1,
                department="Emergency Department (ED)",
                patient_code=intake.patient.patient_code,
                purpose="Acute respiratory distress",
            ),
            staff,
        )
        self.assertEqual(req.status, EquipmentRequestStatus.PENDING)

        approved = approve_equipment_request(
            self.db,
            req.id,
            EquipmentRequestReviewPayload(notes="Approved for immediate ED use"),
            self.admin,
        )
        self.assertEqual(approved.status, EquipmentRequestStatus.APPROVED)

        assigned = assign_device_for_request(
            self.db,
            req.id,
            EquipmentRequestAssignPayload(device_id=device.id),
            staff,
        )
        self.assertEqual(assigned.status, EquipmentRequestStatus.ASSIGNED)
        self.assertEqual(get_category_availability(self.db, "Ventilator").available_quantity, 0)

        returned = return_device_with_condition(
            self.db,
            device.id,
            EquipmentConditionReturnPayload(
                condition="good",
                return_notes="Sanitized and pressure tested",
            ),
            staff,
        )
        self.assertEqual(returned["status"], EquipmentStatus.AVAILABLE.value)
        self.assertEqual(get_category_availability(self.db, "Ventilator").available_quantity, 1)

    def test_workflow_c_staff_register_approve_roster_availability(self) -> None:
        nurse = register_user(
            self.db,
            RegisterRequest(
                full_name="Meera Krishnan",
                email="meera.e2e@hospital.local",
                role=HospitalRole.TRIAGE_NURSE,
                password="StrongPassword!123",
            ),
        )
        self.assertEqual(nurse.approval_status, StaffApprovalStatus.PENDING)

        approved = approve_staff(self.db, nurse.id, self.admin)
        self.assertEqual(approved.approval_status, StaffApprovalStatus.APPROVED)
        self.assertTrue(approved.eligible_for_duty)

        updated = update_staff_assignment(
            self.db,
            nurse.id,
            StaffUpdateRequest(
                department="Cardiac Care (CCU)",
                shift_details="Evening Shift (15:00 - 23:00)",
                availability_status=StaffAvailabilityStatus.ON_DUTY,
            ),
            self.admin,
        )
        self.assertEqual(updated.department, "Cardiac Care (CCU)")
        self.assertEqual(updated.availability_status, StaffAvailabilityStatus.ON_DUTY)

        roster = list_staff_roster(self.db, self.admin)
        self.assertTrue(any(item.id == nurse.id and item.department == "Cardiac Care (CCU)" for item in roster.items))

        avail_groups = list_staff(self.db)
        self.assertGreaterEqual(len(avail_groups), 2)

    def test_workflow_d_login_profile_edit_blocks_privilege_escalation_and_logout(self) -> None:
        # Register regular staff account
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Anita Verma",
                "email": "anita.e2e@hospital.local",
                "role": "triage_nurse",
                "password": "StrongPassword!123",
            },
        )
        self.assertEqual(reg.status_code, 201)
        registered_id = reg.json()["id"]

        # Login with registered credentials
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "identifier": "anita.e2e@hospital.local",
                "password": "StrongPassword!123",
                "remember_me": False,
            },
        )
        self.assertEqual(login.status_code, 200)
        cookie_name = get_settings().session_cookie_name
        self.assertIn(cookie_name, login.cookies)

        # Update own profile; attempt sneaky privilege escalation & target user hijack
        patch_res = self.client.patch(
            "/api/v1/auth/me",
            json={
                "full_name": "Anita Verma RN",
                "department": "Trauma Unit",
                "shift_details": "Night Shift (23:00 - 07:00)",
                "role": "administrator",
                "approval_status": "approved",
                "is_active": False,
                "id": str(self.admin.id),
            },
        )
        self.assertEqual(patch_res.status_code, 200)
        body = patch_res.json()
        self.assertEqual(body["id"], registered_id)
        self.assertEqual(body["full_name"], "Anita Verma RN")
        self.assertEqual(body["department"], "Trauma Unit")
        self.assertEqual(body["shift_details"], "Night Shift (23:00 - 07:00)")
        # Privilege fields MUST remain untouched
        self.assertEqual(body["role"], "triage_nurse")
        self.assertEqual(body["approval_status"], "pending")
        self.assertTrue(body["is_active"])

        # Verify persisted via /auth/me AND directly in database
        me_res = self.client.get("/api/v1/auth/me")
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()["user"]["full_name"], "Anita Verma RN")

        admin_check = self.db.execute(select(User).where(User.id == self.admin.id)).scalar_one()
        self.assertEqual(admin_check.full_name, "Chief Hospital Admin")

        activities = self.db.execute(
            select(OperationalActivity).where(
                OperationalActivity.actor_user_id == uuid.UUID(body["id"])
            )
        ).scalars().all()
        self.assertGreaterEqual(len(activities), 1)
        self.assertTrue(any("updated their profile" in a.summary for a in activities))

        # Logout revokes session cookie
        logout_res = self.client.post("/api/v1/auth/logout")
        self.assertEqual(logout_res.status_code, 204)

        after_logout = self.client.get("/api/v1/auth/me")
        self.assertEqual(after_logout.status_code, 401)
