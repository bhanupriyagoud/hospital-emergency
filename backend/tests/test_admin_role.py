"""Tests for Hospital Administrator role, first-login password change, RBAC & Admin Overview."""

import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, OperationalActivity, User
from app.models.enums import (
    CaseStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    SELF_REGISTERABLE_ROLES,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.schemas.patient import PatientEncounterCreateRequest
from app.services.patient import register_patient_and_encounter


class AdminRoleAndRBACTests(unittest.TestCase):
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
            staff_code="STF-ADM-001",
            username="init_admin",
            email="init.admin@hospital.local",
            full_name="Initial Admin",
            role=HospitalRole.ADMINISTRATOR,
            department="Administration",
            approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.ON_DUTY,
            password_hash=hash_password("InitialAdmin!123"),
            must_change_password=True,
            is_active=True,
        )
        self.coord = User(
            staff_code="STF-CRD-001",
            username="coord_user",
            email="coord@hospital.local",
            full_name="Emergency Coord",
            role=HospitalRole.EMERGENCY_COORDINATOR,
            department="Emergency Department (ED)",
            approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.ON_DUTY,
            password_hash=hash_password("CoordPass!123"),
            must_change_password=False,
            is_active=True,
        )
        self.patient_user = User(
            staff_code=None,
            username="patient_portal_user",
            email="patient@example.com",
            full_name="Patient Account",
            role=HospitalRole.PATIENT,
            approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.UNAVAILABLE,
            password_hash=hash_password("PatientPass!123"),
            must_change_password=False,
            is_active=True,
        )
        self.db.add_all([self.admin, self.coord, self.patient_user])
        self.db.commit()
        self.db.refresh(self.admin)
        self.db.refresh(self.coord)
        self.db.refresh(self.patient_user)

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

    def _login(self, email: str, password: str):
        self.client.cookies.clear()
        return self.client.post(
            "/api/v1/auth/login",
            json={"identifier": email, "password": password, "remember_me": False},
        )

    def test_admin_and_patient_cannot_self_register(self) -> None:
        self.assertNotIn(HospitalRole.ADMINISTRATOR, SELF_REGISTERABLE_ROLES)
        self.assertNotIn(HospitalRole.PATIENT, SELF_REGISTERABLE_ROLES)

        for blocked_role in ("administrator", "patient"):
            res = self.client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Blocked User",
                    "email": f"{blocked_role}.blocked@hospital.local",
                    "role": blocked_role,
                    "password": "StrongPassword!123",
                },
            )
            self.assertEqual(res.status_code, 403)

    def test_admin_first_login_redirects_to_admin_and_enforces_password_change(self) -> None:
        login = self._login("init.admin@hospital.local", "InitialAdmin!123")
        self.assertEqual(login.status_code, 200)
        body = login.json()
        self.assertEqual(body["default_route"], "/admin")
        self.assertTrue(body["user"]["must_change_password"])

        # Reject wrong current password
        bad = self.client.post(
            "/api/v1/auth/change-password",
            json={"current_password": "WrongPassword!1", "new_password": "NewStrongPassword!99"},
        )
        self.assertEqual(bad.status_code, 400)

        # Reject reusing same password
        same = self.client.post(
            "/api/v1/auth/change-password",
            json={"current_password": "InitialAdmin!123", "new_password": "InitialAdmin!123"},
        )
        self.assertEqual(same.status_code, 400)

        # Succeed with strong new password
        ok = self.client.post(
            "/api/v1/auth/change-password",
            json={"current_password": "InitialAdmin!123", "new_password": "NewStrongPassword!99"},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertFalse(ok.json()["must_change_password"])

        # Old password no longer works; new password works
        self.assertEqual(
            self._login("init.admin@hospital.local", "InitialAdmin!123").status_code, 401
        )
        relogin = self._login("init.admin@hospital.local", "NewStrongPassword!99")
        self.assertEqual(relogin.status_code, 200)
        self.assertFalse(relogin.json()["user"]["must_change_password"])

    def test_admin_overview_permissions_and_live_metrics(self) -> None:
        register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name="Test Patient",
                age=30,
                gender=Gender.MALE,
                contact_number="9876543210",
                address="12 Main Road",
                department="Emergency Department (ED)",
                triage_priority=PriorityLevel.P1,
                status=CaseStatus.TRIAGED,
            ),
            actor=self.coord,
        )

        # Non-admins blocked from /api/v1/admin/overview
        self._login("coord@hospital.local", "CoordPass!123")
        self.assertEqual(self.client.get("/api/v1/admin/overview").status_code, 403)

        self._login("patient@example.com", "PatientPass!123")
        self.assertEqual(self.client.get("/api/v1/admin/overview").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/dashboard/summary").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/encounters").status_code, 403)

        # Admin gets real live counts
        self._login("init.admin@hospital.local", "InitialAdmin!123")
        res = self.client.get("/api/v1/admin/overview")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["total_patients"], 1)
        self.assertEqual(data["total_staff"], 3)
        self.assertEqual(data["approved_staff"], 3)
        self.assertEqual(data["on_duty_staff"], 2)

    def test_admin_role_assignment_and_create_additional_admin_with_audit(self) -> None:
        # Coordinator cannot create admins or reassign roles
        self._login("coord@hospital.local", "CoordPass!123")
        self.assertEqual(
            self.client.post(
                "/api/v1/staff/admins",
                json={
                    "full_name": "Rogue Admin",
                    "email": "rogue@hospital.local",
                    "temporary_password": "StrongPassword!123",
                },
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/v1/staff/{self.coord.id}", json={"role": "administrator"}
            ).status_code,
            403,
        )

        # Admin cannot demote themselves
        self._login("init.admin@hospital.local", "InitialAdmin!123")
        self.assertEqual(
            self.client.patch(
                f"/api/v1/staff/{self.admin.id}", json={"role": "physician"}
            ).status_code,
            400,
        )

        # Admin can reassign Coordinator's role -> audited
        reassign = self.client.patch(
            f"/api/v1/staff/{self.coord.id}", json={"role": "physician"}
        )
        self.assertEqual(reassign.status_code, 200)
        self.assertEqual(reassign.json()["role"], "physician")

        # Admin can provision a second Admin (must_change_password=True)
        created = self.client.post(
            "/api/v1/staff/admins",
            json={
                "full_name": "Deputy Admin",
                "email": "deputy.admin@hospital.local",
                "temporary_password": "DeputyAdminPass!123",
            },
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["role"], "administrator")

        # Duplicate email rejected
        dup = self.client.post(
            "/api/v1/staff/admins",
            json={
                "full_name": "Deputy Admin Dup",
                "email": "deputy.admin@hospital.local",
                "temporary_password": "DeputyAdminPass!123",
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Verify audit log recorded role change and admin provisioning
        logs = self.db.execute(select(OperationalActivity)).scalars().all()
        joined = " | ".join(l.summary for l in logs)
        self.assertIn("Role: Emergency Coordinator -> Physician / Attending", joined)
        self.assertIn("Provisioned additional Hospital Administrator account", joined)

    def test_bootstrap_script_prevents_duplicate_initial_admin(self) -> None:
        from unittest.mock import patch
        import os
        from scripts import create_initial_admin

        fresh_engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(fresh_engine)
        FreshSession = sessionmaker(bind=fresh_engine, expire_on_commit=False)

        env_vars = {
            "INITIAL_ADMIN_NAME": "Bootstrap Admin",
            "INITIAL_ADMIN_USERNAME": "boot_admin",
            "INITIAL_ADMIN_EMAIL": "boot.admin@hospital.local",
            "INITIAL_ADMIN_PASSWORD": "BootstrapStrongPassword!99",
        }
        try:
            with patch.object(create_initial_admin, "SessionLocal", FreshSession), patch.dict(
                os.environ, env_vars, clear=False
            ):
                self.assertEqual(create_initial_admin.main(), 0)
                # Second invocation must be refused (prevent duplicate initial Admin)
                self.assertEqual(create_initial_admin.main(), 1)

            with FreshSession() as s:
                admins = s.execute(
                    select(User).where(User.role == HospitalRole.ADMINISTRATOR)
                ).scalars().all()
                self.assertEqual(len(admins), 1)
                self.assertTrue(admins[0].must_change_password)
        finally:
            fresh_engine.dispose()

    def test_admin_modules_staff_approval_beds_and_persistence_after_relogin(self) -> None:
        # 1. Public registration creates PENDING staff accounts
        reg_approve = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Nurse Approve",
                "email": "nurse.approve@hospital.local",
                "role": "triage_nurse",
                "password": "StrongPassword!123",
            },
        )
        reg_reject = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Staff Reject",
                "email": "staff.reject@hospital.local",
                "role": "supply_manager",
                "password": "StrongPassword!123",
            },
        )
        self.assertEqual(reg_approve.status_code, 201)
        self.assertEqual(reg_reject.status_code, 201)
        approve_id = reg_approve.json()["id"]
        reject_id = reg_reject.json()["id"]
        self.assertEqual(reg_approve.json()["approval_status"], "pending")

        # 2. Admin logs in & accesses every core module endpoint
        self._login("init.admin@hospital.local", "InitialAdmin!123")
        for path in (
            "/api/v1/admin/overview",
            "/api/v1/dashboard/summary",
            "/api/v1/encounters",
            "/api/v1/patients",
            "/api/v1/departments",
            "/api/v1/beds/inventory",
            "/api/v1/equipment/devices",
            "/api/v1/staff/roster",
            "/api/v1/transfers",
            "/api/v1/activity",
        ):
            self.assertEqual(self.client.get(path).status_code, 200, f"Admin blocked on {path}")

        # 3. Approve one registration & reject the other
        self.assertEqual(
            self.client.post(f"/api/v1/staff/{approve_id}/approve").json()["approval_status"],
            "approved",
        )
        self.assertEqual(
            self.client.post(f"/api/v1/staff/{reject_id}/reject").json()["approval_status"],
            "rejected",
        )

        # 4. Admin creates department + bed, allocates to patient, and releases bed
        dept = self.client.post("/api/v1/departments", json={"code": "ED", "name": "Emergency Department (ED)"})
        self.assertEqual(dept.status_code, 201)
        bed = self.client.post(
            "/api/v1/beds/inventory",
            json={
                "bed_code": "ED-901",
                "department": "Emergency Department (ED)",
                "bed_category": "Emergency",
                "bed_type": "Trauma",
                "floor_or_ward": "Ground",
            },
        )
        self.assertEqual(bed.status_code, 201)
        bed_id = bed.json()["id"]

        intake = self.client.post(
            "/api/v1/encounters",
            json={
                "full_name": "Bed Admin Patient",
                "age": 44,
                "gender": "female",
                "contact_number": "9876543210",
                "address": "20 Hospital Ave",
                "department": "Emergency Department (ED)",
                "triage_priority": "P1",
                "status": "triaged",
            },
        )
        self.assertEqual(intake.status_code, 201)
        enc_id = intake.json()["encounter"]["id"]

        hold = self.client.post(
            f"/api/v1/encounters/{enc_id}/bed-hold",
            json={"bed_id": bed_id, "hold_minutes": 10},
        )
        self.assertEqual(hold.status_code, 201)
        self.assertEqual(
            self.client.post(f"/api/v1/bed-holds/{hold.json()['id']}/confirm").status_code,
            200,
        )
        self.assertEqual(self.client.post(f"/api/v1/beds/{bed_id}/release").status_code, 200)

        # 5. Logout & login again -> role, approvals & overview persist
        self.assertEqual(self.client.post("/api/v1/auth/logout").status_code, 204)
        self.assertEqual(self._login("init.admin@hospital.local", "InitialAdmin!123").status_code, 200)
        overview = self.client.get("/api/v1/admin/overview").json()
        self.assertEqual(overview["active_emergency_cases"], 1)
        self.assertEqual(overview["available_beds"], 1)

        # 6. Emergency Coordinator continues working without Admin permissions
        self.assertEqual(self.client.post("/api/v1/auth/logout").status_code, 204)
        self._login("coord@hospital.local", "CoordPass!123")
        self.assertEqual(self.client.get("/api/v1/dashboard/summary").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/admin/overview").status_code, 403)

    def test_role_permissions_departments_beds_reports_and_transfers(self) -> None:
        # Coordinator cannot manage role permissions or admin reports
        self._login("coord@hospital.local", "CoordPass!123")
        self.assertEqual(self.client.get("/api/v1/admin/roles").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/admin/reports?report_type=patients").status_code, 403)

        # Admin manages role permissions matrix (persisted + audited)
        self._login("init.admin@hospital.local", "InitialAdmin!123")
        matrix = self.client.get("/api/v1/admin/roles")
        self.assertEqual(matrix.status_code, 200)
        self.assertEqual(len(matrix.json()["roles"]), 5)

        updated = self.client.put(
            "/api/v1/admin/roles/supply_manager",
            json={"permissions": {"patient_view": True}},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertTrue(updated.json()["permissions"]["patient_view"])

        # Department edit & deactivate/reactivate
        dept = self.client.post("/api/v1/departments", json={"code": "GEN", "name": "General Ward"})
        self.assertEqual(dept.status_code, 201)
        dept_id = dept.json()["id"]
        deact = self.client.patch(f"/api/v1/departments/{dept_id}", json={"is_active": False})
        self.assertEqual(deact.status_code, 200)
        self.assertFalse(deact.json()["is_active"])

        # Bed edit & safe delete (blocked when occupied, allowed when available)
        bed = self.client.post(
            "/api/v1/beds/inventory",
            json={
                "bed_code": "GEN-101",
                "department": "General Ward",
                "bed_category": "Standard",
                "bed_type": "Standard",
                "floor_or_ward": "Floor 1",
            },
        )
        bed_id = bed.json()["id"]
        edited = self.client.patch(f"/api/v1/beds/{bed_id}", json={"bed_code": "GEN-102"})
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()["bed_code"], "GEN-102")

        intake = self.client.post(
            "/api/v1/encounters",
            json={
                "full_name": "Delete Guard Patient",
                "age": 35,
                "gender": "male",
                "contact_number": "9876543210",
                "address": "10 Care Street",
                "department": "General Ward",
                "triage_priority": "P3",
                "status": "triaged",
            },
        )
        self.client.post(
            f"/api/v1/encounters/{intake.json()['encounter']['id']}/bed-hold",
            json={"bed_id": bed_id, "hold_minutes": 10},
        )
        self.assertEqual(self.client.delete(f"/api/v1/beds/{bed_id}").status_code, 409)
        self.client.post(f"/api/v1/beds/{bed_id}/release")
        self.assertEqual(self.client.delete(f"/api/v1/beds/{bed_id}").status_code, 204)

        # Transfers create, update & dispatcher assignment
        tr = self.client.post(
            "/api/v1/transfers",
            json={
                "direction": "outgoing",
                "from_unit": "Emergency Department (ED)",
                "to_unit": "City Trauma Center",
                "priority": "P1",
                "notes": "Requires ventilator support",
            },
        )
        self.assertEqual(tr.status_code, 201)
        tr_upd = self.client.patch(
            f"/api/v1/transfers/{tr.json()['id']}",
            json={"status": "in_transit", "assigned_dispatcher_id": str(self.coord.id)},
        )
        self.assertEqual(tr_upd.status_code, 200)
        self.assertEqual(tr_upd.json()["status"], "in_transit")

        # Reports & CSV export
        for rtype in ("patients", "emergencies", "priorities", "beds", "departments", "staff_availability", "staff_approvals", "equipment", "transfers"):
            r = self.client.get(f"/api/v1/admin/reports?report_type={rtype}")
            self.assertEqual(r.status_code, 200, f"Report {rtype} failed")
        csv_res = self.client.get("/api/v1/admin/reports/export?report_type=patients")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("text/csv", csv_res.headers.get("content-type", ""))
        self.assertIn("patient_code", csv_res.text)
