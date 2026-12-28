"""Persistent metadata model for securely stored patient medical documents."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import DocumentCategory


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PatientDocument(Base):
    """Metadata record for a medical document stored privately on disk.

    Files are never stored under public URLs and are never analyzed to infer
    diagnosis or triage priority.
    """

    __tablename__ = "patient_documents"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    document_code: Mapped[str] = mapped_column(
        String(40), unique=True, index=True, nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("encounters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    category: Mapped[DocumentCategory] = mapped_column(
        Enum(DocumentCategory, name="document_category", native_enum=False),
        index=True,
        nullable=False,
        default=DocumentCategory.OTHER,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(
        String(120), unique=True, nullable=False
    )
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
