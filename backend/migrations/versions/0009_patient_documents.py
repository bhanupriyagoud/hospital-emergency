"""Add patient_documents table for private medical document metadata.

Revision ID: 0009_patient_documents
Revises: 0008_equipment_requests
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0009_patient_documents"
down_revision: str | None = "0008_equipment_requests"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "patient_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_code", sa.String(length=40), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("encounter_id", sa.Uuid(), nullable=False),
        sa.Column(
            "category",
            sa.Enum(
                "checkup_report",
                "prescription",
                "blood_test",
                "xray_scan",
                "medical_history",
                "other",
                name="document_category",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_extension", sa.String(length=16), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=120), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["encounter_id"], ["encounters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index(
        "ix_patient_documents_document_code",
        "patient_documents",
        ["document_code"],
        unique=True,
    )
    op.create_index(
        "ix_patient_documents_patient_id",
        "patient_documents",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        "ix_patient_documents_encounter_id",
        "patient_documents",
        ["encounter_id"],
        unique=False,
    )
    op.create_index(
        "ix_patient_documents_category",
        "patient_documents",
        ["category"],
        unique=False,
    )
    op.create_index(
        "ix_patient_documents_uploaded_at",
        "patient_documents",
        ["uploaded_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_patient_documents_uploaded_at", table_name="patient_documents")
    op.drop_index("ix_patient_documents_category", table_name="patient_documents")
    op.drop_index("ix_patient_documents_encounter_id", table_name="patient_documents")
    op.drop_index("ix_patient_documents_patient_id", table_name="patient_documents")
    op.drop_index("ix_patient_documents_document_code", table_name="patient_documents")
    op.drop_table("patient_documents")
