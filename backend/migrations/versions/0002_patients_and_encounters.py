"""Add patients and encounters tables linked by foreign key.

Revision ID: 0002_patients_and_encounters
Revises: 0001_initial_schema
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0002_patients_and_encounters"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "patients",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("patient_code", sa.String(length=32), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("age", sa.Integer(), nullable=False),
        sa.Column(
            "gender",
            sa.Enum(
                "MALE",
                "FEMALE",
                "OTHER",
                "PREFER_NOT_TO_SAY",
                name="patient_gender",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("contact_number", sa.String(length=32), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "age >= 0 AND age <= 130", name="ck_patients_valid_age_range"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_patients_created_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_patients"),
    )
    op.create_index(
        "ix_patients_patient_code", "patients", ["patient_code"], unique=True
    )
    op.create_index(
        "ix_patients_registered_at", "patients", ["registered_at"], unique=False
    )

    op.create_table(
        "encounters",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("encounter_code", sa.String(length=32), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column("chief_complaint", sa.String(length=240), nullable=True),
        sa.Column("arrived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "INCOMING_EMS",
                "TRIAGED",
                "AWAITING_BED",
                "IN_TREATMENT",
                "DISCHARGED",
                "TRANSFERRED",
                name="encounter_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "triage_priority",
            sa.Enum(
                "P1", "P2", "P3", "P4", name="encounter_priority", native_enum=False
            ),
            nullable=False,
        ),
        sa.Column("registered_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_encounters_department_id_departments",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name="fk_encounters_patient_id_patients",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["registered_by_user_id"],
            ["users.id"],
            name="fk_encounters_registered_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_encounters"),
    )
    op.create_index(
        "ix_encounters_arrived_at", "encounters", ["arrived_at"], unique=False
    )
    op.create_index(
        "ix_encounters_department", "encounters", ["department"], unique=False
    )
    op.create_index(
        "ix_encounters_encounter_code",
        "encounters",
        ["encounter_code"],
        unique=True,
    )
    op.create_index(
        "ix_encounters_patient_id", "encounters", ["patient_id"], unique=False
    )
    op.create_index(
        "ix_encounters_status", "encounters", ["status"], unique=False
    )
    op.create_index(
        "ix_encounters_triage_priority",
        "encounters",
        ["triage_priority"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_encounters_triage_priority", table_name="encounters")
    op.drop_index("ix_encounters_status", table_name="encounters")
    op.drop_index("ix_encounters_patient_id", table_name="encounters")
    op.drop_index("ix_encounters_encounter_code", table_name="encounters")
    op.drop_index("ix_encounters_department", table_name="encounters")
    op.drop_index("ix_encounters_arrived_at", table_name="encounters")
    op.drop_table("encounters")
    op.drop_index("ix_patients_registered_at", table_name="patients")
    op.drop_index("ix_patients_patient_code", table_name="patients")
    op.drop_table("patients")
