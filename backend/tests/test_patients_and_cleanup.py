"""Tests for Patient/Encounter intake, retrieval, RBAC, and dashboard totals."""

import unittest

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import require_roles
from app.models import Base, Department, Encounter, OperationalActivity, Patient
from app.models.enums import CaseStatus, Gender, HospitalRole, PriorityLevel
from app.schemas.auth import RegisterRequest
from app.schemas.patient import PatientEncounterCreateRequest
from app.services.auth import register_user
from app.services.dashboard import get_dashboard_summary
from app.services.patient import list_encounters, register_patient_and_encounter


class PatientAndEncounterTests(unittest.TestCase):
    """Verify real Patient/Encounter persistence, filtering, and RBAC."""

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
                full_name="Coord User",
                email="coord@hospital.org",
                role=HospitalRole.EMERGENCY_COORDINATOR,
                password="StrongPassword1",
            ),
        )
        self.dispatcher = register_user(
            self.db,
            RegisterRequest(
                full_name="Dispatch User",
                email="dispatch@hospital.org",
                role=HospitalRole.AMBULANCE_DISPATCHER,
                password="StrongPassword1",
            ),
        )

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_triage_priority_is_required_never_inferred(self) -> None:
        with self.assertRaises(ValidationError):
            PatientEncounterCreateRequest.model_validate(
                {
                    "full_name": "Missing Priority",
                    "age": 30,
                    "gender": "male",
                    "contact_number": "9876543210",
                    "address": "10 Station Road",
                    "department": "Emergency Dept (ED)",
                }
            )

    def test_intake_role_enforcement(self) -> None:
        checker = require_roles(
            HospitalRole.EMERGENCY_COORDINATOR,
            HospitalRole.PHYSICIAN,
            HospitalRole.TRIAGE_NURSE,
            HospitalRole.ADMINISTRATOR,
        )
        self.assertEqual(checker(current_user=self.coordinator).id, self.coordinator.id)
        with self.assertRaises(HTTPException) as ctx:
            checker(current_user=self.dispatcher)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_register_retrieve_filter_and_dashboard_totals(self) -> None:
        dept = Department(
            code="ED",
            name="Emergency Dept (ED)",
            total_beds=10,
            occupied_beds=4,
            is_synthetic_seed=False,
        )
        self.db.add(dept)
        self.db.commit()

        result_p1 = register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name="Rohan Kulkarni",
                age=52,
                gender=Gender.MALE,
                contact_number="9876543210",
                address="44 MG Road, Pune",
                department="Emergency Dept (ED)",
                triage_priority=PriorityLevel.P1,
                status=CaseStatus.IN_TREATMENT,
                chief_complaint="Chest discomfort",
            ),
            actor=self.coordinator,
        )
        result_p3 = register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name="Meera Joshi",
                age=29,
                gender=Gender.FEMALE,
                contact_number="9123456789",
                address="7 Park Lane, Pune",
                department="Trauma Unit",
                triage_priority=PriorityLevel.P3,
                status=CaseStatus.AWAITING_BED,
            ),
            actor=self.coordinator,
        )

        # Verify persisted rows and no PII leaked into activity log summaries
        self.assertEqual(len(self.db.execute(select(Patient)).all()), 2)
        self.assertEqual(len(self.db.execute(select(Encounter)).all()), 2)
        activity_rows = self.db.execute(select(OperationalActivity)).scalars().all()
        for row in activity_rows:
            self.assertNotIn("Rohan Kulkarni", row.summary)
            self.assertNotIn("98765 43210", row.summary)
            self.assertNotIn("44 MG Road", row.summary)

        # Filter tests
        only_p1 = list_encounters(self.db, priority=PriorityLevel.P1)
        self.assertEqual([e.id for e in only_p1], [result_p1.encounter.id])

        search_meera = list_encounters(self.db, query="Meera")
        self.assertEqual([e.id for e in search_meera], [result_p3.encounter.id])

        by_dept = list_encounters(self.db, department="Trauma Unit")
        self.assertEqual(len(by_dept), 1)

        # Dashboard calculation strictly matches DB rows
        summary = get_dashboard_summary(self.db)
        self.assertEqual(summary.kpis.active_cases, 2)
        self.assertEqual(summary.kpis.critical_cases, 1)
        self.assertEqual(summary.kpis.waiting_cases, 1)
        self.assertEqual(summary.kpis.available_beds, 6)
        self.assertFalse(summary.has_synthetic_data)


if __name__ == "__main__":
    unittest.main()
