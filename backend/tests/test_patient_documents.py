"""Automated tests for secure private medical document upload, validation, RBAC, and audit logging."""

import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, OperationalActivity, PatientDocument, User
from app.models.enums import (
    CaseStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.schemas.patient import PatientEncounterCreateRequest
from app.services.patient import register_patient_and_encounter

# Minimal valid synthetic binary payloads
SAMPLE_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
SAMPLE_JPG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
SAMPLE_PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


class PatientDocumentUploadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.upload_root = Path(self.temp_dir.name)
        settings = get_settings()
        self._orig_upload_dir = settings.private_upload_dir
        self._orig_max_mb = settings.max_document_size_mb
        settings.private_upload_dir = str(self.upload_root)
        settings.max_document_size_mb = 1

        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.SessionLocal()

        self.admin = self._make_user(
            "admin_doc", "admin.doc@hospital.local", HospitalRole.ADMINISTRATOR, "Administration"
        )
        self.ed_nurse = self._make_user(
            "ed_nurse", "ed.nurse@hospital.local", HospitalRole.TRIAGE_NURSE, "Emergency Department (ED)"
        )
        self.icu_doc = self._make_user(
            "icu_doc", "icu.doc@hospital.local", HospitalRole.PHYSICIAN, "Intensive Care Unit (ICU)"
        )
        self.supply_mgr = self._make_user(
            "supply_mgr", "supply@hospital.local", HospitalRole.SUPPLY_MANAGER, "Supply"
        )

        self.intake = register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name="Synthetic Test Patient",
                age=38,
                gender=Gender.FEMALE,
                contact_number="9876543210",
                address="100 Test Lane",
                department="Emergency Department (ED)",
                triage_priority=PriorityLevel.P2,
                status=CaseStatus.TRIAGED,
            ),
            actor=self.ed_nurse,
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
        settings = get_settings()
        settings.private_upload_dir = self._orig_upload_dir
        settings.max_document_size_mb = self._orig_max_mb
        self.db.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _make_user(self, username: str, email: str, role: HospitalRole, dept: str) -> User:
        user = User(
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
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def _login(self, email: str) -> None:
        self.client.cookies.clear()
        res = self.client.post(
            "/api/v1/auth/login",
            json={"identifier": email, "password": "StrongPass!123", "remember_me": False},
        )
        self.assertEqual(res.status_code, 200)

    def test_optional_registration_works_with_zero_documents(self) -> None:
        self._login(self.ed_nurse.email)
        res = self.client.get(f"/api/v1/encounters/{self.intake.encounter.id}/documents")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), [])

    def test_upload_pdf_jpg_png_stream_and_audit_logs(self) -> None:
        self._login(self.ed_nurse.email)
        enc_id = self.intake.encounter.id
        pat_id = self.intake.patient.id

        samples = [
            ("checkup.pdf", SAMPLE_PDF, "application/pdf", "checkup_report"),
            ("xray.jpg", SAMPLE_JPG, "image/jpeg", "xray_scan"),
            ("lab_report.png", SAMPLE_PNG, "image/png", "blood_test"),
        ]
        uploaded_ids: list[str] = []
        for fname, raw, mime, cat in samples:
            res = self.client.post(
                f"/api/v1/encounters/{enc_id}/documents",
                files={"file": (fname, io.BytesIO(raw), mime)},
                data={"category": cat},
            )
            self.assertEqual(res.status_code, 201, res.text)
            body = res.json()
            self.assertEqual(body["original_filename"], fname)
            self.assertEqual(body["patient_id"], str(pat_id))
            self.assertEqual(body["encounter_id"], str(enc_id))
            self.assertEqual(body["category"], cat)
            self.assertNotIn("storage_key", body)
            uploaded_ids.append(body["id"])

        # Stored privately with UUID keys (never original filenames)
        stored_files = list(self.upload_root.iterdir())
        self.assertEqual(len(stored_files), 3)
        for p in stored_files:
            self.assertNotIn(p.name, {"checkup.pdf", "xray.jpg", "lab_report.png"})

        # Patient-level list returns all 3 linked documents
        pat_list = self.client.get(f"/api/v1/patients/{pat_id}/documents")
        self.assertEqual(pat_list.status_code, 200)
        self.assertEqual(len(pat_list.json()), 3)

        # Download & inline view return exact bytes + safe security headers
        dl = self.client.get(f"/api/v1/documents/{uploaded_ids[0]}/download?disposition=attachment")
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content, SAMPLE_PDF)
        self.assertEqual(dl.headers.get("x-content-type-options"), "nosniff")
        self.assertIn("attachment", dl.headers.get("content-disposition", ""))

        view = self.client.get(f"/api/v1/documents/{uploaded_ids[1]}/download?disposition=inline")
        self.assertEqual(view.status_code, 200)
        self.assertEqual(view.content, SAMPLE_JPG)
        self.assertIn("inline", view.headers.get("content-disposition", ""))

        # Audit entries exist for Upload, Viewed list, Downloaded, Viewed
        logs = self.db.execute(
            select(OperationalActivity).where(OperationalActivity.category == "Document")
        ).scalars().all()
        summaries = " | ".join(log.summary for log in logs)
        self.assertIn("Uploaded", summaries)
        self.assertIn("Downloaded", summaries)
        self.assertIn("Viewed", summaries)

    def test_validation_rejects_bad_ext_spoofed_bytes_empty_oversize_no_orphans(self) -> None:
        self._login(self.ed_nurse.email)
        enc_id = self.intake.encounter.id

        # Disallowed extension
        r_ext = self.client.post(
            f"/api/v1/encounters/{enc_id}/documents",
            files={"file": ("script.exe", io.BytesIO(b"MZ123"), "application/octet-stream")},
        )
        self.assertEqual(r_ext.status_code, 400)

        # Double extension
        r_dbl = self.client.post(
            f"/api/v1/encounters/{enc_id}/documents",
            files={"file": ("report.php.pdf", io.BytesIO(SAMPLE_PDF), "application/pdf")},
        )
        self.assertEqual(r_dbl.status_code, 400)

        # Spoofed magic bytes (plain text disguised as PDF)
        r_spoof = self.client.post(
            f"/api/v1/encounters/{enc_id}/documents",
            files={"file": ("fake.pdf", io.BytesIO(b"not really a pdf"), "application/pdf")},
        )
        self.assertEqual(r_spoof.status_code, 400)

        # MIME mismatch
        r_mime = self.client.post(
            f"/api/v1/encounters/{enc_id}/documents",
            files={"file": ("fake.png", io.BytesIO(SAMPLE_PNG), "application/pdf")},
        )
        self.assertEqual(r_mime.status_code, 400)

        # Empty file
        r_empty = self.client.post(
            f"/api/v1/encounters/{enc_id}/documents",
            files={"file": ("empty.pdf", io.BytesIO(b""), "application/pdf")},
        )
        self.assertEqual(r_empty.status_code, 400)

        # Oversized (> 1 MB test limit)
        huge_pdf = SAMPLE_PDF + (b"0" * (1024 * 1024 + 50))
        r_big = self.client.post(
            f"/api/v1/encounters/{enc_id}/documents",
            files={"file": ("huge.pdf", io.BytesIO(huge_pdf), "application/pdf")},
        )
        self.assertEqual(r_big.status_code, 413)

        # Ensure zero DB rows and zero orphan files created
        self.assertEqual(len(self.db.execute(select(PatientDocument)).scalars().all()), 0)
        self.assertEqual(len(list(self.upload_root.iterdir())), 0)

    def test_db_failure_rolls_back_and_cleans_up_stored_file(self) -> None:
        self._login(self.ed_nurse.email)
        enc_id = self.intake.encounter.id
        with patch.object(Session, "commit", side_effect=RuntimeError("simulated DB failure")):
            res = self.client.post(
                f"/api/v1/encounters/{enc_id}/documents",
                files={"file": ("safe.pdf", io.BytesIO(SAMPLE_PDF), "application/pdf")},
            )
        self.assertEqual(res.status_code, 500)
        self.assertEqual(len(list(self.upload_root.iterdir())), 0)
        self.assertEqual(len(self.db.execute(select(PatientDocument)).scalars().all()), 0)

    def test_rbac_and_department_isolation(self) -> None:
        # ED nurse uploads valid document
        self._login(self.ed_nurse.email)
        res = self.client.post(
            f"/api/v1/encounters/{self.intake.encounter.id}/documents",
            files={"file": ("prescription.pdf", io.BytesIO(SAMPLE_PDF), "application/pdf")},
            data={"category": "prescription"},
        )
        self.assertEqual(res.status_code, 201)
        doc_id = res.json()["id"]

        # Supply manager cannot upload, list, or download (403)
        self._login(self.supply_mgr.email)
        self.assertEqual(
            self.client.get(f"/api/v1/encounters/{self.intake.encounter.id}/documents").status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/documents/{doc_id}/download").status_code,
            403,
        )

        # ICU physician cannot view/download ED patient's document (403)
        self._login(self.icu_doc.email)
        self.assertEqual(
            self.client.get(f"/api/v1/encounters/{self.intake.encounter.id}/documents").status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/patients/{self.intake.patient.id}/documents").status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/documents/{doc_id}/download").status_code,
            403,
        )

        # Administrator has hospital-wide oversight and can view/download
        self._login(self.admin.email)
        self.assertEqual(
            self.client.get(f"/api/v1/encounters/{self.intake.encounter.id}/documents").status_code,
            200,
        )
        self.assertEqual(
            self.client.get(f"/api/v1/documents/{doc_id}/download").status_code,
            200,
        )
