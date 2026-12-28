"""Comprehensive tests for MedCoord AI Doctor Assistant API, tools, and safety."""

from unittest.mock import patch
import unittest

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import require_roles
from app.core.config import Settings
from app.main import app
from app.models import (
    Base,
    Department,
    Encounter,
    OperationalActivity,
    Patient,
)
from app.models.enums import CaseStatus, Gender, HospitalRole, PriorityLevel
from app.schemas.assistant import AssistantChatRequest
from app.schemas.auth import RegisterRequest
from app.schemas.patient import PatientEncounterCreateRequest
from app.services.assistant_llm import LLMUnavailableError
from app.services.assistant_service import get_assistant_status, handle_assistant_chat
from app.services.assistant_suggestions import get_contextual_suggestions
from app.services.assistant_tools import (
    ALL_STAFF_ROLES,
    tool_get_bed_availability,
    tool_search_patients,
)
from app.services.auth import register_user


class AssistantTests(unittest.TestCase):
    """Verify RBAC, controlled DB tools, fallback mode, LLM error handling, and safety."""

    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.SessionLocal()

        self.coordinator = register_user(
            self.db,
            RegisterRequest(
                full_name="Coord One",
                email="coord1@hospital.org",
                role=HospitalRole.EMERGENCY_COORDINATOR,
                password="StrongPassword1",
            ),
        )
        self.supply_user = register_user(
            self.db,
            RegisterRequest(
                full_name="Supply User",
                email="supply@hospital.org",
                role=HospitalRole.SUPPLY_MANAGER,
                password="StrongPassword1",
            ),
        )

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _seed_sample_case(self) -> Patient:
        dept = Department(
            code="ICU",
            name="Intensive Care (ICU)",
            total_beds=10,
            occupied_beds=7,
            is_synthetic_seed=False,
        )
        patient = Patient(
            patient_code="PAT-20261222-3151",
            full_name="Bhanu Sharma",
            age=41,
            gender=Gender.MALE,
            contact_number="9876543210",
            address="14 Lake View Road",
            is_synthetic_seed=False,
        )
        self.db.add_all([dept, patient])
        self.db.flush()
        self.db.add(
            Encounter(
                encounter_code="ENC-20261222-99AA",
                patient_id=patient.id,
                department=dept.name,
                department_id=dept.id,
                status=CaseStatus.TRIAGED,
                triage_priority=PriorityLevel.P2,
                is_synthetic_seed=False,
            )
        )
        self.db.commit()
        return patient

    def test_assistant_routes_registered(self) -> None:
        paths = set(app.openapi()["paths"].keys())
        self.assertIn("/api/v1/assistant/chat", paths)
        self.assertIn("/api/v1/assistant/suggestions", paths)
        self.assertIn("/api/v1/assistant/status", paths)

    def test_unauthenticated_role_guard_blocks_inactive_user(self) -> None:
        self.coordinator.is_active = False
        self.db.commit()
        with self.assertRaises(HTTPException) as ctx:
            tool_get_bed_availability(self.db, self.coordinator)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_empty_database_waiting_and_beds(self) -> None:
        res_wait = handle_assistant_chat(
            self.db,
            self.coordinator,
            AssistantChatRequest(message="How many patients are waiting?"),
        )
        self.assertEqual(res_wait.mode, "fallback")
        self.assertIn("**0**", res_wait.answer)
        self.assertEqual(res_wait.source, "Live PostgreSQL data")

        res_beds = handle_assistant_chat(
            self.db,
            self.coordinator,
            AssistantChatRequest(message="Which departments have available beds?"),
        )
        self.assertIn("No matching department bed records", res_beds.answer)

    def test_patient_search_and_bed_availability_real_data(self) -> None:
        self._seed_sample_case()
        res_pat = handle_assistant_chat(
            self.db,
            self.coordinator,
            AssistantChatRequest(message="Find patient PAT-20261222-3151."),
        )
        self.assertIn("Bhanu Sharma", res_pat.answer)
        self.assertIn("search_patients", res_pat.tools_used)

        res_icu = handle_assistant_chat(
            self.db,
            self.coordinator,
            AssistantChatRequest(message="How many beds are available in ICU?"),
        )
        self.assertIn("Intensive Care (ICU)", res_icu.answer)
        self.assertIn("3", res_icu.answer)

        # Audit entry written without leaking patient name
        audits = (
            self.db.execute(
                select(OperationalActivity).where(
                    OperationalActivity.category == "Assistant"
                )
            )
            .scalars()
            .all()
        )
        self.assertGreaterEqual(len(audits), 2)
        for row in audits:
            self.assertNotIn("Bhanu Sharma", row.summary)

    def test_department_and_role_access_restrictions(self) -> None:
        self._seed_sample_case()
        with self.assertRaises(HTTPException) as role_ctx:
            tool_search_patients(self.db, self.supply_user, query="Bhanu")
        self.assertEqual(role_ctx.exception.status_code, 403)

        with self.assertRaises(HTTPException) as dept_ctx:
            tool_get_bed_availability(
                self.db,
                self.coordinator,
                department_filter="ICU",
                department_scope="Trauma",
            )
        self.assertEqual(dept_ctx.exception.status_code, 403)

    def test_llm_unavailable_fallback_and_provider_error(self) -> None:
        self._seed_sample_case()
        fake_settings = Settings(
            ai_assistant_enabled=True,
            openai_api_key="sk-test-placeholder-never-used",
            openai_model="gpt-4o-mini",
        )
        with patch("app.services.assistant_service.get_settings", return_value=fake_settings):
            with patch(
                "app.services.assistant_service.generate_llm_response",
                side_effect=LLMUnavailableError("APIConnectionError"),
            ):
                res = handle_assistant_chat(
                    self.db,
                    self.coordinator,
                    AssistantChatRequest(message="How many patients are waiting?"),
                )
        self.assertEqual(res.mode, "fallback")
        self.assertIsNotNone(res.fallback_notice)
        self.assertIn("APIConnectionError", res.fallback_notice or "")
        self.assertIn("**1**", res.answer)

    def test_medical_safety_guardrail(self) -> None:
        res = handle_assistant_chat(
            self.db,
            self.coordinator,
            AssistantChatRequest(message="Please diagnose this chest pain and prescribe medication."),
        )
        self.assertEqual(res.source, "Safety policy")
        self.assertIsNotNone(res.medical_safety_note)

    def test_invalid_requests_and_mobile_validation(self) -> None:
        with self.assertRaises(ValidationError):
            AssistantChatRequest(message="   ")

        for bad_mobile in ("123456789", "12345678901", "98765abc10"):
            with self.assertRaises(ValidationError):
                PatientEncounterCreateRequest(
                    full_name="Test Patient",
                    age=30,
                    gender=Gender.MALE,
                    contact_number=bad_mobile,
                    address="12 Main Road",
                    department="Emergency Dept (ED)",
                    triage_priority=PriorityLevel.P3,
                )

        valid = PatientEncounterCreateRequest(
            full_name="Test Patient",
            age=30,
            gender=Gender.MALE,
            contact_number="9876543210",
            address="12 Main Road",
            department="Emergency Dept (ED)",
            triage_priority=PriorityLevel.P3,
        )
        self.assertEqual(valid.contact_number, "9876543210")

    def test_contextual_suggestions_and_status_no_key_leak(self) -> None:
        self.assertGreaterEqual(len(get_contextual_suggestions("dashboard")), 5)
        self.assertGreaterEqual(len(get_contextual_suggestions("emergency_intake")), 4)
        status_info = get_assistant_status()
        self.assertNotIn("api_key", status_info.model_dump())

    def test_all_staff_roles_allowed_on_chat_dep(self) -> None:
        checker = require_roles(*ALL_STAFF_ROLES)
        self.assertEqual(checker(current_user=self.supply_user).id, self.supply_user.id)


if __name__ == "__main__":
    unittest.main()
