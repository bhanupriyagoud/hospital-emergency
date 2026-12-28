"""Secure private storage, validation, authorization, and audit logging for medical documents."""

from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import re
import secrets
import uuid

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.document import PatientDocument
from app.models.enums import ActivityTone, DocumentCategory, HospitalRole
from app.models.operations import OperationalActivity
from app.models.patient import Encounter, Patient
from app.models.user import User
from app.schemas.document import DOCUMENT_CATEGORY_LABELS, PatientDocumentResponse
from app.services.auth import ROLE_LABELS

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    "pdf": {"application/pdf"},
    "jpg": {"image/jpeg"},
    "jpeg": {"image/jpeg"},
    "png": {"image/png"},
}

CANONICAL_MIME: dict[str, str] = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
}

FORBIDDEN_EMBEDDED_EXTENSIONS: frozenset[str] = frozenset(
    {
        "exe",
        "dll",
        "bat",
        "cmd",
        "sh",
        "ps1",
        "js",
        "mjs",
        "vbs",
        "php",
        "py",
        "rb",
        "pl",
        "html",
        "htm",
        "svg",
        "msi",
        "jar",
    }
)

OVERSIGHT_ROLES: frozenset[HospitalRole] = frozenset(
    {HospitalRole.ADMINISTRATOR, HospitalRole.EMERGENCY_COORDINATOR}
)

DOCUMENT_CLINICAL_ROLES: tuple[HospitalRole, ...] = (
    HospitalRole.ADMINISTRATOR,
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.PHYSICIAN,
    HospitalRole.TRIAGE_NURSE,
)

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._\- ()]+")


def _generate_doc_code() -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"DOC-{date_part}-{secrets.token_hex(2).upper()}"


def _sanitize_display_filename(raw_name: str | None) -> str:
    """Keep a clean, safe filename for UI display and Content-Disposition only."""
    if not raw_name or "\x00" in raw_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid document filename.",
        )
    # Strip any directory components supplied by client
    basename = os.path.basename(raw_name.replace("\\", "/")).strip()
    if not basename or basename.startswith("."):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid document filename.",
        )
    cleaned = SAFE_FILENAME_RE.sub("_", basename).strip(" .")
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid document filename.",
        )
    return cleaned[:200]


def _validate_extension_and_mime(filename: str, content_type: str | None) -> str:
    parts = filename.lower().split(".")
    if len(parts) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must have a valid extension (PDF, JPG, JPEG, or PNG).",
        )
    ext = parts[-1]
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Only PDF, JPG, JPEG, and PNG files are allowed.",
        )
    for middle_part in parts[1:-1]:
        if middle_part in FORBIDDEN_EMBEDDED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Suspicious double file extension rejected.",
            )
    normalized_mime = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized_mime not in ALLOWED_EXTENSIONS[ext]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File MIME type does not match its extension.",
        )
    return ext


def _validate_magic_bytes(data: bytes, ext: str) -> None:
    """Verify actual binary file signature matches the declared format."""
    if ext == "pdf":
        # PDF files begin with %PDF- (allow minimal leading whitespace just in case)
        if not data[:16].lstrip().startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content is not a valid PDF document.",
            )
    elif ext in ("jpg", "jpeg"):
        if not data.startswith(b"\xff\xd8\xff"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content is not a valid JPEG image.",
            )
    elif ext == "png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content is not a valid PNG image.",
            )


def _check_department_access(actor: User, department_name: str) -> None:
    """Enforce department-scoped access for physicians and triage nurses."""
    if actor.role in OVERSIGHT_ROLES:
        return
    user_dept = (actor.department or "").strip().lower()
    if not user_dept or user_dept == "administration":
        return
    if user_dept != department_name.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have department permission to access this patient's documents.",
        )


def _resolve_private_path(storage_key: str) -> Path:
    storage_root = get_settings().private_upload_path.resolve()
    storage_root.mkdir(parents=True, exist_ok=True)
    # Only allow flat UUID-style keys with no path separators
    if "/" in storage_key or "\\" in storage_key or ".." in storage_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage reference.",
        )
    target = (storage_root / storage_key).resolve()
    if target.parent != storage_root:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage path.",
        )
    return target


def _log_doc_audit(
    db: Session,
    actor: User,
    summary: str,
    tone: ActivityTone = ActivityTone.INFO,
) -> None:
    db.add(
        OperationalActivity(
            category="Document",
            summary=summary,
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=tone,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )


def _to_response(
    doc: PatientDocument,
    patient_code: str,
    encounter_code: str,
    uploader_name: str,
) -> PatientDocumentResponse:
    return PatientDocumentResponse(
        id=doc.id,
        document_code=doc.document_code,
        patient_id=doc.patient_id,
        patient_code=patient_code,
        encounter_id=doc.encounter_id,
        encounter_code=encounter_code,
        category=doc.category,
        category_label=DOCUMENT_CATEGORY_LABELS.get(doc.category, doc.category.value),
        original_filename=doc.original_filename,
        file_extension=doc.file_extension,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        uploaded_by_user_id=doc.uploaded_by_user_id,
        uploaded_by_name=uploader_name,
        uploaded_at=doc.uploaded_at,
    )


async def upload_encounter_document(
    db: Session,
    encounter_id: uuid.UUID,
    upload: UploadFile,
    category: DocumentCategory,
    actor: User,
) -> PatientDocumentResponse:
    """Validate, store privately, record metadata, and audit a medical document upload."""
    encounter = db.execute(
        select(Encounter).where(Encounter.id == encounter_id)
    ).scalar_one_or_none()
    if encounter is None:
        raise HTTPException(status_code=404, detail="Encounter not found.")

    _check_department_access(actor, encounter.department)

    patient = db.execute(
        select(Patient).where(Patient.id == encounter.patient_id)
    ).scalar_one_or_none()
    if patient is None:
        raise HTTPException(status_code=404, detail="Linked patient not found.")

    display_name = _sanitize_display_filename(upload.filename)
    ext = _validate_extension_and_mime(display_name, upload.content_type)

    settings = get_settings()
    max_bytes = settings.max_document_size_bytes
    chunks: list[bytes] = []
    total_size = 0
    while True:
        chunk = await upload.read(65536)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds the maximum allowed size of {settings.max_document_size_mb} MB.",
            )
        chunks.append(chunk)

    if total_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    payload_bytes = b"".join(chunks)
    _validate_magic_bytes(payload_bytes, ext)

    digest = hashlib.sha256(payload_bytes).hexdigest()
    storage_key = f"{uuid.uuid4().hex}.{ext}"
    final_path = _resolve_private_path(storage_key)
    temp_path = _resolve_private_path(f"{storage_key}.tmp")

    # Write atomically first; clean up on any failure so no orphan file remains.
    try:
        with open(temp_path, "wb") as handle:
            handle.write(payload_bytes)
        os.replace(temp_path, final_path)
    except OSError as exc:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to store uploaded file securely.",
        ) from exc

    doc = PatientDocument(
        document_code=_generate_doc_code(),
        patient_id=patient.id,
        encounter_id=encounter.id,
        category=category,
        original_filename=display_name,
        file_extension=ext,
        mime_type=CANONICAL_MIME[ext],
        file_size_bytes=total_size,
        sha256_hash=digest,
        storage_key=storage_key,
        uploaded_by_user_id=actor.id,
    )
    try:
        db.add(doc)
        db.flush()
        _log_doc_audit(
            db,
            actor,
            (
                f"Uploaded {doc.document_code} ({DOCUMENT_CATEGORY_LABELS.get(category, category.value)}, "
                f"{ext.upper()}, {total_size} bytes) for {encounter.encounter_code} ({patient.patient_code})."
            ),
            ActivityTone.SUCCESS,
        )
        db.commit()
        db.refresh(doc)
    except Exception as exc:
        db.rollback()
        final_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to record document metadata. Upload was rolled back.",
        ) from exc

    return _to_response(doc, patient.patient_code, encounter.encounter_code, actor.full_name)


def list_encounter_documents(
    db: Session,
    encounter_id: uuid.UUID,
    actor: User,
) -> list[PatientDocumentResponse]:
    """List documents linked to an encounter (enforcing department RBAC + audit log)."""
    encounter = db.execute(
        select(Encounter).where(Encounter.id == encounter_id)
    ).scalar_one_or_none()
    if encounter is None:
        raise HTTPException(status_code=404, detail="Encounter not found.")
    _check_department_access(actor, encounter.department)

    patient = db.execute(
        select(Patient).where(Patient.id == encounter.patient_id)
    ).scalar_one()

    docs = (
        db.execute(
            select(PatientDocument)
            .where(PatientDocument.encounter_id == encounter.id)
            .order_by(desc(PatientDocument.uploaded_at))
        )
        .scalars()
        .all()
    )
    uploader_ids = {d.uploaded_by_user_id for d in docs if d.uploaded_by_user_id}
    uploader_map: dict[uuid.UUID, str] = {}
    if uploader_ids:
        for u in db.execute(select(User).where(User.id.in_(uploader_ids))).scalars().all():
            uploader_map[u.id] = u.full_name

    _log_doc_audit(
        db,
        actor,
        f"Viewed document list ({len(docs)} file(s)) for {encounter.encounter_code} ({patient.patient_code}).",
        ActivityTone.INFO,
    )
    db.commit()

    return [
        _to_response(
            d,
            patient.patient_code,
            encounter.encounter_code,
            uploader_map.get(d.uploaded_by_user_id, "Hospital Staff") if d.uploaded_by_user_id else "Hospital Staff",
        )
        for d in docs
    ]


def list_patient_documents(
    db: Session,
    patient_id: uuid.UUID,
    actor: User,
) -> list[PatientDocumentResponse]:
    """List all documents linked to a patient across permitted encounters."""
    patient = db.execute(
        select(Patient).where(Patient.id == patient_id)
    ).scalar_one_or_none()
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found.")

    encounters = (
        db.execute(select(Encounter).where(Encounter.patient_id == patient.id))
        .scalars()
        .all()
    )
    allowed_enc_map: dict[uuid.UUID, Encounter] = {}
    for enc in encounters:
        if actor.role in OVERSIGHT_ROLES:
            allowed_enc_map[enc.id] = enc
        else:
            user_dept = (actor.department or "").strip().lower()
            if not user_dept or user_dept == "administration" or user_dept == enc.department.strip().lower():
                allowed_enc_map[enc.id] = enc

    if encounters and not allowed_enc_map:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have department permission to access this patient's documents.",
        )

    docs: list[PatientDocument] = []
    if allowed_enc_map:
        docs = list(
            db.execute(
                select(PatientDocument)
                .where(
                    PatientDocument.patient_id == patient.id,
                    PatientDocument.encounter_id.in_(list(allowed_enc_map.keys())),
                )
                .order_by(desc(PatientDocument.uploaded_at))
            )
            .scalars()
            .all()
        )

    uploader_ids = {d.uploaded_by_user_id for d in docs if d.uploaded_by_user_id}
    uploader_map: dict[uuid.UUID, str] = {}
    if uploader_ids:
        for u in db.execute(select(User).where(User.id.in_(uploader_ids))).scalars().all():
            uploader_map[u.id] = u.full_name

    _log_doc_audit(
        db,
        actor,
        f"Viewed patient document list ({len(docs)} file(s)) for {patient.patient_code}.",
        ActivityTone.INFO,
    )
    db.commit()

    return [
        _to_response(
            d,
            patient.patient_code,
            allowed_enc_map[d.encounter_id].encounter_code,
            uploader_map.get(d.uploaded_by_user_id, "Hospital Staff") if d.uploaded_by_user_id else "Hospital Staff",
        )
        for d in docs
    ]


def get_document_for_stream(
    db: Session,
    document_id: uuid.UUID,
    actor: User,
    disposition: str,
) -> tuple[Path, PatientDocument]:
    """Authorize, locate private file path, and log view/download access."""
    doc = db.execute(
        select(PatientDocument).where(PatientDocument.id == document_id)
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    encounter = db.execute(
        select(Encounter).where(Encounter.id == doc.encounter_id)
    ).scalar_one()
    _check_department_access(actor, encounter.department)

    patient = db.execute(
        select(Patient).where(Patient.id == doc.patient_id)
    ).scalar_one()

    file_path = _resolve_private_path(doc.storage_key)
    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document file could not be located in private storage.",
        )

    verb = "Downloaded" if disposition == "attachment" else "Viewed"
    _log_doc_audit(
        db,
        actor,
        f"{verb} {doc.document_code} ({doc.file_extension.upper()}) for {encounter.encounter_code} ({patient.patient_code}).",
        ActivityTone.INFO,
    )
    db.commit()
    return file_path, doc
