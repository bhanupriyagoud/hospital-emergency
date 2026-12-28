"""Authenticated API routes for secure private medical document upload & access."""

from typing import Literal
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.enums import DocumentCategory
from app.models.user import User
from app.schemas.document import PatientDocumentResponse
from app.services.documents import (
    DOCUMENT_CLINICAL_ROLES,
    get_document_for_stream,
    list_encounter_documents,
    list_patient_documents,
    upload_encounter_document,
)

router = APIRouter(tags=["Medical Documents"])


@router.post(
    "/encounters/{encounter_id}/documents",
    response_model=PatientDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a single medical document linked to an encounter and patient",
)
async def upload_document(
    encounter_id: uuid.UUID,
    file: UploadFile = File(...),
    category: DocumentCategory = Form(default=DocumentCategory.OTHER),
    current_user: User = Depends(require_roles(*DOCUMENT_CLINICAL_ROLES)),
    db: Session = Depends(get_db),
) -> PatientDocumentResponse:
    return await upload_encounter_document(db, encounter_id, file, category, current_user)


@router.get(
    "/encounters/{encounter_id}/documents",
    response_model=list[PatientDocumentResponse],
    summary="List medical documents attached to an emergency encounter",
)
def get_encounter_documents(
    encounter_id: uuid.UUID,
    current_user: User = Depends(require_roles(*DOCUMENT_CLINICAL_ROLES)),
    db: Session = Depends(get_db),
) -> list[PatientDocumentResponse]:
    return list_encounter_documents(db, encounter_id, current_user)


@router.get(
    "/patients/{patient_id}/documents",
    response_model=list[PatientDocumentResponse],
    summary="List all permitted medical documents linked to a patient",
)
def get_patient_documents(
    patient_id: uuid.UUID,
    current_user: User = Depends(require_roles(*DOCUMENT_CLINICAL_ROLES)),
    db: Session = Depends(get_db),
) -> list[PatientDocumentResponse]:
    return list_patient_documents(db, patient_id, current_user)


@router.get(
    "/documents/{document_id}/download",
    summary="Stream a private medical document securely after authorization",
)
def download_document(
    document_id: uuid.UUID,
    disposition: Literal["inline", "attachment"] = Query(default="attachment"),
    current_user: User = Depends(require_roles(*DOCUMENT_CLINICAL_ROLES)),
    db: Session = Depends(get_db),
) -> FileResponse:
    file_path, doc = get_document_for_stream(db, document_id, current_user, disposition)
    safe_name = doc.original_filename.replace('"', "")
    return FileResponse(
        path=file_path,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store, private",
        },
    )
