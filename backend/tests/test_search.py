"""Tests for unified case-insensitive PostgreSQL global search."""

import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.models import Base, EmergencyCase, Encounter, Patient
from app.models.enums import CaseStatus, Gender, PriorityLevel
from app.services.search import search_records


class GlobalSearchTests(unittest.TestCase):
    """Verify partial case-insensitive search across patients, encounters, and cases."""

    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.SessionLocal()

        self.patient_with_enc = Patient(
            patient_code="PAT-20261222-AAA1",
            full_name="Aarav Deshmukh",
            age=38,
            gender=Gender.MALE,
            contact_number="+91 98000 11111",
            address="12 Residency Road",
            is_synthetic_seed=False,
        )
        self.patient_only = Patient(
            patient_code="PAT-20261222-BBB2",
            full_name="Sneha Kulkarni",
            age=27,
            gender=Gender.FEMALE,
            contact_number="+91 98000 22222",
            address="55 FC Road",
            is_synthetic_seed=False,
        )
        self.db.add_all([self.patient_with_enc, self.patient_only])
        self.db.flush()

        self.db.add(
            Encounter(
                encounter_code="ENC-20261222-C1C1",
                patient_id=self.patient_with_enc.id,
                department="Emergency Dept (ED)",
                chief_complaint="Acute dizziness",
                status=CaseStatus.TRIAGED,
                triage_priority=PriorityLevel.P2,
                is_synthetic_seed=False,
            )
        )
        self.db.add(
            EmergencyCase(
                case_code="ER-9901",
                priority=PriorityLevel.P1,
                complaint="Severe trauma",
                zone="Resus Bay 4",
                status=CaseStatus.IN_TREATMENT,
                assigned_role="Trauma Team",
                is_synthetic_seed=False,
            )
        )
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_search_route_registered(self) -> None:
        self.assertIn("/api/v1/search", app.openapi()["paths"])

    def test_partial_case_insensitive_search_by_name_and_ids(self) -> None:
        by_name = search_records(self.db, query="desh")
        self.assertEqual(by_name.total, 1)
        self.assertEqual(by_name.results[0].type, "encounter")
        self.assertEqual(by_name.results[0].primary_code, "ENC-20261222-C1C1")

        by_patient_code = search_records(self.db, query="aaa1")
        self.assertEqual(by_patient_code.total, 1)
        self.assertEqual(by_patient_code.results[0].secondary_code, "PAT-20261222-AAA1")

        by_enc_code = search_records(self.db, query="c1c1")
        self.assertEqual(by_enc_code.total, 1)
        self.assertEqual(by_enc_code.results[0].title, "Aarav Deshmukh")

        by_standalone_patient = search_records(self.db, query="sneha")
        self.assertEqual(by_standalone_patient.total, 1)
        self.assertEqual(by_standalone_patient.results[0].type, "patient")
        self.assertEqual(by_standalone_patient.results[0].primary_code, "PAT-20261222-BBB2")

    def test_search_by_case_id_and_zone(self) -> None:
        by_case = search_records(self.db, query="9901")
        self.assertEqual(by_case.total, 1)
        self.assertEqual(by_case.results[0].type, "case")

        by_zone = search_records(self.db, query="resus bay")
        self.assertEqual(by_zone.total, 1)
        self.assertEqual(by_zone.results[0].department_or_zone, "Resus Bay 4")

    def test_empty_and_no_match(self) -> None:
        self.assertEqual(search_records(self.db, query="   ").total, 0)
        self.assertEqual(search_records(self.db, query="nonexistent-xyz").total, 0)


if __name__ == "__main__":
    unittest.main()
