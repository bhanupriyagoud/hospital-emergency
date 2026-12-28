"""Unit and integration tests for real auth, RBAC, and dashboard aggregation."""

import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import require_roles
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.models import (
    Base,
    Department,
    Encounter,
    Patient,
    PatientTransfer,
    User,
)
from app.models.enums import (
    CaseStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    TransferDirection,
    TransferStatus,
)
from app.schemas.auth import LoginRequest, RegisterRequest
from unittest.mock import patch

from app.core.config import Settings
from app.services.auth import (
    authenticate_user,
    get_default_route_for_role,
    register_user,
    resolve_session,
    revoke_session,
    to_public_user,
)
from app.services.patient import register_patient_and_encounter
from app.schemas.patient import PatientEncounterCreateRequest
from app.services.dashboard import get_dashboard_summary


class AuthAndDashboardTests(unittest.TestCase):
    """Verify scrypt auth, revocable sessions, RBAC, and DB-backed summaries."""

    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.SessionLocal()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_password_hashing_and_verification(self) -> None:
        stored = hash_password("StrongPass99")
        self.assertNotIn("StrongPass99", stored)
        self.assertTrue(verify_password("StrongPass99", stored))
        self.assertFalse(verify_password("WrongPass99", stored))

    def test_session_token_hashing(self) -> None:
        raw = generate_session_token()
        self.assertNotEqual(raw, hash_session_token(raw))
        self.assertEqual(len(hash_session_token(raw)), 64)

    def test_register_login_resolve_logout_flow(self) -> None:
        user = register_user(
            self.db,
            RegisterRequest(
                full_name="Dr. Maya Rao",
                email="maya.rao@hospital.org",
                role=HospitalRole.EMERGENCY_COORDINATOR,
                password="SecurePassword1",
            ),
        )
        self.assertEqual(user.email, "maya.rao@hospital.org")

        # Duplicate email rejected with 409
        with self.assertRaises(HTTPException) as dup_ctx:
            register_user(
                self.db,
                RegisterRequest(
                    full_name="Duplicate",
                    email="maya.rao@hospital.org",
                    role=HospitalRole.PHYSICIAN,
                    password="SecurePassword1",
                ),
            )
        self.assertEqual(dup_ctx.exception.status_code, 409)

        # Unregistered account returns explicit prompt to register first
        with self.assertRaises(HTTPException) as missing_ctx:
            authenticate_user(
                self.db,
                LoginRequest(
                    identifier="nobody@hospital.org",
                    password="AnyPassword1",
                ),
            )
        self.assertEqual(missing_ctx.exception.status_code, 401)
        self.assertEqual(
            missing_ctx.exception.detail,
            "Account not found. Please register before signing in.",
        )

        # Wrong password rejected with 401
        with self.assertRaises(HTTPException) as bad_ctx:
            authenticate_user(
                self.db,
                LoginRequest(
                    identifier="maya.rao@hospital.org",
                    password="BadPassword1",
                ),
            )
        self.assertEqual(bad_ctx.exception.status_code, 401)

        # Inactive user rejected with 403
        user.is_active = False
        self.db.commit()
        with self.assertRaises(HTTPException) as inactive_ctx:
            authenticate_user(
                self.db,
                LoginRequest(
                    identifier="maya.rao@hospital.org",
                    password="SecurePassword1",
                ),
            )
        self.assertEqual(inactive_ctx.exception.status_code, 403)
        user.is_active = True
        self.db.commit()

        # Correct credentials issue revocable session
        authed_user, raw_token, _session = authenticate_user(
            self.db,
            LoginRequest(
                identifier="maya.rao@hospital.org",
                password="SecurePassword1",
                remember_me=False,
            ),
        )
        self.assertEqual(authed_user.id, user.id)
        resolved = resolve_session(self.db, raw_token)
        self.assertIsNotNone(resolved)

        # Self-registering as administrator is rejected with 403
        with self.assertRaises(HTTPException) as admin_ctx:
            register_user(
                self.db,
                RegisterRequest(
                    full_name="Unauthorized Admin",
                    email="unauth.admin@hospital.org",
                    role=HospitalRole.ADMINISTRATOR,
                    password="SecurePassword1",
                ),
            )
        self.assertEqual(admin_ctx.exception.status_code, 403)

        # Public response excludes password fields and DB hash is not plaintext
        public_dump = to_public_user(user).model_dump()
        self.assertNotIn("password", public_dump)
        self.assertNotIn("password_hash", public_dump)
        self.assertNotEqual(user.password_hash, "SecurePassword1")
        self.assertTrue(user.password_hash.startswith("scrypt$"))

        # Verify patient registration never creates a staff/patient login account
        users_before = len(self.db.execute(select(User.id)).all())
        register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name="Separate Patient",
                age=31,
                gender=Gender.MALE,
                contact_number="9876543210",
                address="12 Main Road",
                department="Emergency Dept (ED)",
                triage_priority=PriorityLevel.P3,
            ),
            actor=user,
        )
        users_after = len(self.db.execute(select(User.id)).all())
        self.assertEqual(users_after, users_before)

        # Logout revokes session immediately
        revoke_session(self.db, raw_token)
        self.assertIsNone(resolve_session(self.db, raw_token))

    def test_staff_email_domain_allowlist_and_role_routes(self) -> None:
        restricted = Settings(allowed_staff_email_domains="hospital.org")
        with patch("app.services.auth.get_settings", return_value=restricted):
            with self.assertRaises(HTTPException) as ctx:
                register_user(
                    self.db,
                    RegisterRequest(
                        full_name="External Person",
                        email="person@gmail.com",
                        role=HospitalRole.TRIAGE_NURSE,
                        password="StrongPassword1",
                    ),
                )
            self.assertEqual(ctx.exception.status_code, 403)

            allowed_user = register_user(
                self.db,
                RegisterRequest(
                    full_name="Hospital Nurse",
                    email="nurse@hospital.org",
                    role=HospitalRole.TRIAGE_NURSE,
                    password="StrongPassword1",
                ),
            )
            self.assertEqual(allowed_user.role, HospitalRole.TRIAGE_NURSE)

        self.assertEqual(get_default_route_for_role(HospitalRole.ADMINISTRATOR), "/admin")
        self.assertEqual(get_default_route_for_role(HospitalRole.EMERGENCY_COORDINATOR), "/dashboard")
        self.assertEqual(get_default_route_for_role(HospitalRole.PHYSICIAN), "/patient-queue")
        self.assertEqual(get_default_route_for_role(HospitalRole.TRIAGE_NURSE), "/emergency-intake")
        self.assertEqual(get_default_route_for_role(HospitalRole.AMBULANCE_DISPATCHER), "/patient-transfers")
        self.assertEqual(get_default_route_for_role(HospitalRole.SUPPLY_MANAGER), "/equipment-management")

    def test_role_enforcement_dependency(self) -> None:
        user = register_user(
            self.db,
            RegisterRequest(
                full_name="Alex Nurse",
                email="alex.nurse@hospital.org",
                role=HospitalRole.TRIAGE_NURSE,
                password="NursePassword1",
            ),
        )
        checker = require_roles(
            HospitalRole.ADMINISTRATOR,
            HospitalRole.EMERGENCY_COORDINATOR,
        )
        with self.assertRaises(HTTPException) as ctx:
            checker(current_user=user)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_empty_database_dashboard_returns_zeros(self) -> None:
        summary = get_dashboard_summary(self.db)
        self.assertEqual(summary.kpis.active_cases, 0)
        self.assertEqual(summary.kpis.waiting_cases, 0)
        self.assertEqual(summary.kpis.available_beds, 0)
        self.assertEqual(summary.kpis.pending_transfers, 0)
        self.assertEqual(summary.bed_occupancy, [])
        self.assertEqual(summary.equipment, [])
        self.assertEqual(summary.staff, [])
        self.assertEqual(summary.patient_queue, [])
        self.assertFalse(summary.has_synthetic_data)

    def test_populated_dashboard_aggregates_accurately(self) -> None:
        dept = Department(
            code="ED",
            name="Emergency Dept",
            total_beds=20,
            occupied_beds=15,
            is_synthetic_seed=True,
        )
        self.db.add(dept)
        self.db.flush()

        patient = Patient(
            patient_code="PAT-TEST-001",
            full_name="Test Patient",
            age=45,
            gender=Gender.FEMALE,
            contact_number="+91 9876543210",
            address="123 Main Street",
            is_synthetic_seed=False,
        )
        self.db.add(patient)
        self.db.flush()

        self.db.add(
            Encounter(
                encounter_code="ENC-TEST-001",
                patient_id=patient.id,
                department=dept.name,
                department_id=dept.id,
                chief_complaint="Respiratory distress",
                status=CaseStatus.TRIAGED,
                triage_priority=PriorityLevel.P1,
                is_synthetic_seed=False,
            )
        )
        self.db.add(
            PatientTransfer(
                transfer_code="TR-101",
                direction=TransferDirection.INCOMING,
                from_unit="Clinic A",
                to_unit="ED",
                priority=PriorityLevel.P1,
                status=TransferStatus.PENDING,
                is_synthetic_seed=True,
            )
        )
        self.db.commit()

        summary = get_dashboard_summary(self.db)
        self.assertEqual(summary.kpis.active_cases, 1)
        self.assertEqual(summary.kpis.critical_cases, 1)
        self.assertEqual(summary.kpis.waiting_cases, 1)
        self.assertEqual(summary.kpis.available_beds, 5)
        self.assertEqual(summary.kpis.pending_transfers, 1)
        self.assertTrue(summary.has_synthetic_data)


if __name__ == "__main__":
    unittest.main()
