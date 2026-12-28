"""Tests for Staff Management, RBAC enforcement, approval lifecycle & live Staff Availability."""

import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import require_roles
from app.core.security import hash_password
from app.models import Base, User
from app.models.enums import (
    HospitalRole,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.schemas.auth import RegisterRequest
from app.schemas.staff import StaffUpdateRequest
from app.services.auth import register_user, resolve_session, authenticate_user
from app.schemas.auth import LoginRequest
from app.services.dashboard import get_dashboard_summary, list_staff
from app.services.staff import (
    approve_staff,
    list_staff_roster,
    reject_staff,
    set_staff_active_state,
    update_staff_assignment,
)


class StaffManagementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.Session()

        self.admin = User(
            staff_code="STF-2026-ADMIN",
            username="hospital_admin",
            email="admin@hospital.local",
            full_name="Chief Admin",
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

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_registration_appears_without_duplicates_and_gates_duty_eligibility(self) -> None:
        nurse = register_user(
            self.db,
            RegisterRequest(
                full_name="Priya Nair",
                email="priya.nair@hospital.local",
                role=HospitalRole.TRIAGE_NURSE,
                password="StrongPassword!123",
            ),
        )
        self.assertIsNotNone(nurse.staff_code)
        self.assertEqual(nurse.approval_status, StaffApprovalStatus.PENDING)
        self.assertEqual(nurse.availability_status, StaffAvailabilityStatus.OFF_DUTY)

        # Admin sees all registered users including pending (no duplicates)
        admin_roster = list_staff_roster(self.db, self.admin)
        self.assertTrue(admin_roster.is_admin_view)
        self.assertEqual(admin_roster.summary.total_registered, 2)
        self.assertEqual(admin_roster.summary.pending_count, 1)
        nurse_row = next(i for i in admin_roster.items if i.id == nurse.id)
        self.assertFalse(nurse_row.eligible_for_duty)

        # Dashboard Staff Availability retrieves real users (never empty!)
        staff_groups = list_staff(self.db)
        self.assertGreaterEqual(len(staff_groups), 2)
        dash = get_dashboard_summary(self.db)
        self.assertGreaterEqual(len(dash.staff), 2)

        # Non-admin sees only approved & active eligible staff
        nurse_view = list_staff_roster(self.db, nurse)
        self.assertFalse(nurse_view.is_admin_view)
        self.assertEqual(nurse_view.summary.total_registered, 1)

        # Pending staff CANNOT be assigned ON_DUTY or AVAILABLE
        with self.assertRaises(HTTPException) as blocked:
            update_staff_assignment(
                self.db,
                nurse.id,
                StaffUpdateRequest(availability_status=StaffAvailabilityStatus.ON_DUTY),
                self.admin,
            )
        self.assertEqual(blocked.exception.status_code, 400)

        # Admin approves nurse -> becomes eligible and AVAILABLE
        approved = approve_staff(self.db, nurse.id, self.admin)
        self.assertEqual(approved.approval_status, StaffApprovalStatus.APPROVED)
        self.assertTrue(approved.eligible_for_duty)
        self.assertEqual(approved.availability_status, StaffAvailabilityStatus.AVAILABLE)

        # Assign department, shift, and ON_DUTY
        updated = update_staff_assignment(
            self.db,
            nurse.id,
            StaffUpdateRequest(
                department="Emergency Dept (ED)",
                shift_details="Day Shift (07:00 - 15:00)",
                availability_status=StaffAvailabilityStatus.ON_DUTY,
            ),
            self.admin,
        )
        self.assertEqual(updated.department, "Emergency Dept (ED)")
        self.assertEqual(updated.shift_details, "Day Shift (07:00 - 15:00)")
        self.assertEqual(updated.availability_status, StaffAvailabilityStatus.ON_DUTY)

        # Filter by department, role, availability
        filtered = list_staff_roster(
            self.db,
            self.admin,
            department="Emergency Dept (ED)",
            role=HospitalRole.TRIAGE_NURSE,
            availability=StaffAvailabilityStatus.ON_DUTY,
        )
        self.assertEqual(len(filtered.items), 1)
        self.assertEqual(filtered.items[0].staff_code, nurse.staff_code)

        # Authenticate nurse, then deactivate -> revokes session & blocks duty
        _u, raw_token, _sess = authenticate_user(
            self.db,
            LoginRequest(identifier="priya.nair@hospital.local", password="StrongPassword!123"),
        )
        self.assertIsNotNone(resolve_session(self.db, raw_token))

        deactivated = set_staff_active_state(
            self.db, nurse.id, is_active=False, actor=self.admin
        )
        self.assertFalse(deactivated.is_active)
        self.assertFalse(deactivated.eligible_for_duty)
        self.assertIsNone(resolve_session(self.db, raw_token))

        # Reactivate, then reject -> also ineligible for duty
        reactivated = set_staff_active_state(
            self.db, nurse.id, is_active=True, actor=self.admin
        )
        self.assertTrue(reactivated.is_active)
        rejected = reject_staff(self.db, nurse.id, self.admin)
        self.assertEqual(rejected.approval_status, StaffApprovalStatus.REJECTED)
        self.assertFalse(rejected.eligible_for_duty)

        with self.assertRaises(HTTPException) as rej_blocked:
            update_staff_assignment(
                self.db,
                nurse.id,
                StaffUpdateRequest(availability_status=StaffAvailabilityStatus.AVAILABLE),
                self.admin,
            )
        self.assertEqual(rej_blocked.exception.status_code, 400)

    def test_only_administrator_passes_staff_admin_rbac_guard(self) -> None:
        checker = require_roles(HospitalRole.ADMINISTRATOR)
        self.assertEqual(checker(current_user=self.admin).id, self.admin.id)

        coord = register_user(
            self.db,
            RegisterRequest(
                full_name="Sam Coordinator",
                email="sam@hospital.local",
                role=HospitalRole.EMERGENCY_COORDINATOR,
                password="StrongPassword!123",
            ),
        )
        with self.assertRaises(HTTPException) as denied:
            checker(current_user=coord)
        self.assertEqual(denied.exception.status_code, 403)

    def test_staff_roster_route_is_not_shadowed_by_dashboard_staff_route(self) -> None:
        from fastapi.testclient import TestClient
        from app.api.deps import get_current_user
        from app.db.session import get_db
        from app.main import app

        def _override_db():
            yield self.db

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_current_user] = lambda: self.admin
        try:
            client = TestClient(app)
            r_legacy = client.get("/api/v1/staff")
            self.assertEqual(r_legacy.status_code, 200)
            self.assertIsInstance(r_legacy.json(), list)

            r_roster = client.get("/api/v1/staff/roster")
            self.assertEqual(r_roster.status_code, 200)
            body = r_roster.json()
            self.assertIn("summary", body)
            self.assertIn("items", body)
            self.assertTrue(body["is_admin_view"])
            self.assertEqual(body["summary"]["total_registered"], 1)
        finally:
            app.dependency_overrides.clear()

    def test_on_duty_off_duty_on_leave_persist_and_match_dashboard(self) -> None:
        nurse = register_user(
            self.db,
            RegisterRequest(
                full_name="Dr. Meena Rao",
                email="meena.rao@hospital.local",
                role=HospitalRole.PHYSICIAN,
                password="StrongPassword!123",
            ),
        )
        approve_staff(self.db, nurse.id, self.admin)

        # Transition On Duty -> On Leave -> Off Duty -> On Duty
        on_duty = update_staff_assignment(
            self.db,
            nurse.id,
            StaffUpdateRequest(availability_status=StaffAvailabilityStatus.ON_DUTY),
            self.admin,
        )
        self.assertEqual(on_duty.availability_status, StaffAvailabilityStatus.ON_DUTY)
        self.assertEqual(on_duty.availability_label, "On Duty")
        self.assertEqual(list_staff_roster(self.db, self.admin).summary.on_duty_count, 2)

        on_leave = update_staff_assignment(
            self.db,
            nurse.id,
            StaffUpdateRequest(availability_status=StaffAvailabilityStatus.ON_LEAVE),
            self.admin,
        )
        self.assertEqual(on_leave.availability_status, StaffAvailabilityStatus.ON_LEAVE)
        self.assertEqual(on_leave.availability_label, "On Leave")
        roster_leave = list_staff_roster(self.db, self.admin)
        self.assertEqual(roster_leave.summary.on_leave_count, 1)
        self.assertEqual(roster_leave.summary.on_duty_count, 1)

        # Verify Account Status stays Approved + Active even when Off Duty / On Leave
        self.assertEqual(on_leave.approval_status, StaffApprovalStatus.APPROVED)
        self.assertTrue(on_leave.is_active)

        # Dashboard staff availability reflects the change (only admin is on duty now)
        groups = list_staff(self.db)
        total_on_duty_dash = sum(g.on_duty for g in groups)
        self.assertEqual(total_on_duty_dash, 1)

        off_duty = update_staff_assignment(
            self.db,
            nurse.id,
            StaffUpdateRequest(availability_status=StaffAvailabilityStatus.OFF_DUTY),
            self.admin,
        )
        self.assertEqual(off_duty.availability_status, StaffAvailabilityStatus.OFF_DUTY)
        self.assertEqual(list_staff_roster(self.db, self.admin).summary.off_duty_count, 1)

        # Re-read fresh DB session to confirm persistence
        self.db.expire_all()
        fresh = next(i for i in list_staff_roster(self.db, self.admin).items if i.id == nurse.id)
        self.assertEqual(fresh.availability_status, StaffAvailabilityStatus.OFF_DUTY)
        self.assertEqual(fresh.approval_status, StaffApprovalStatus.APPROVED)
