"""Pydantic schemas for securely stored patient medical documents."""

from datetime import datetime
import uuid

from pydantic import BaseModel

from app.models.enums import DocumentCategory

DOCUMENT_CATEGORY_LABELS: dict[DocumentCategory, str] = {
    DocumentCategory.CHECKUP_REPORT: "Previous Checkup Report",
    DocumentCategory.PRESCRIPTION: "Previous Prescription",
    DocumentCategory.BLOOD_TEST: "Blood Test Report",
    DocumentCategory.XRAY_SCAN: "X-Ray / Scan Report",
    DocumentCategory.MEDICAL_HISTORY: "Medical History",
    DocumentCategory.OTHER: "Other Medical Record",
}


class PatientDocumentResponse(BaseModel):
    """Safe metadata returned to authorized staff (never exposes disk paths)."""

    id: uuid.UUID
    document_code: str
    patient_id: uuid.UUID
    patient_code: str
    encounter_id: uuid.UUID
    encounter_code: str
    category: DocumentCategory
    category_label: str
    original_filename: str
    file_extension: str
    mime_type: str
    file_size_bytes: int
    uploaded_by_user_id: uuid.UUID | None = None
    uploaded_by_name: str
    uploaded_at: datetime
