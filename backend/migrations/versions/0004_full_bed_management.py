"""Add bed category/ward, encounter bed category, waiting list, and history tables.

Revision ID: 0004_full_bed_management
Revises: 0003_bed_allocation_workflow
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0004_full_bed_management"
down_revision: str | None = "0003_bed_allocation_workflow"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "beds",
        sa.Column(
            "bed_category",
            sa.String(length=60),
            nullable=False,
            server_default="Standard",
        ),
    )
    op.add_column(
        "beds",
        sa.Column(
            "floor_or_ward",
            sa.String(length=80),
            nullable=False,
            server_default="Ground Floor",
        ),
    )
    op.add_column(
        "encounters",
        sa.Column("required_bed_category", sa.String(length=60), nullable=True),
    )

    op.create_table(
        "bed_waiting_list",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("encounter_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("required_department", sa.String(length=120), nullable=False),
        sa.Column("required_bed_type", sa.String(length=60), nullable=False),
        sa.Column(
            "clinical_priority",
            sa.Enum("P1", "P2", "P3", "P4", name="waiting_priority", native_enum=False),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "WAITING",
                "BED_AVAILABLE",
                "ALLOCATED",
                "CANCELLED",
                name="waiting_list_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["encounter_id"],
            ["encounters.id"],
            name="fk_bed_waiting_list_encounter_id_encounters",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name="fk_bed_waiting_list_patient_id_patients",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bed_waiting_list"),
        sa.UniqueConstraint("encounter_id", name="uq_bed_waiting_list_encounter_id"),
    )
    op.create_index(
        "ix_bed_waiting_list_clinical_priority",
        "bed_waiting_list",
        ["clinical_priority"],
        unique=False,
    )
    op.create_index(
        "ix_bed_waiting_list_created_at",
        "bed_waiting_list",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_bed_waiting_list_encounter_id",
        "bed_waiting_list",
        ["encounter_id"],
        unique=True,
    )
    op.create_index(
        "ix_bed_waiting_list_patient_id",
        "bed_waiting_list",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        "ix_bed_waiting_list_required_department",
        "bed_waiting_list",
        ["required_department"],
        unique=False,
    )
    op.create_index(
        "ix_bed_waiting_list_status",
        "bed_waiting_list",
        ["status"],
        unique=False,
    )

    op.create_table(
        "bed_allocation_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("encounter_id", sa.Uuid(), nullable=True),
        sa.Column("patient_id", sa.Uuid(), nullable=True),
        sa.Column("patient_code", sa.String(length=32), nullable=True),
        sa.Column("patient_name", sa.String(length=160), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("previous_bed_id", sa.Uuid(), nullable=True),
        sa.Column("previous_bed_code", sa.String(length=32), nullable=True),
        sa.Column("new_bed_id", sa.Uuid(), nullable=True),
        sa.Column("new_bed_code", sa.String(length=32), nullable=True),
        sa.Column("staff_user_id", sa.Uuid(), nullable=True),
        sa.Column("staff_name", sa.String(length=160), nullable=False),
        sa.Column("allocated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["encounter_id"],
            ["encounters.id"],
            name="fk_bed_allocation_history_encounter_id_encounters",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["new_bed_id"],
            ["beds.id"],
            name="fk_bed_allocation_history_new_bed_id_beds",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name="fk_bed_allocation_history_patient_id_patients",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["previous_bed_id"],
            ["beds.id"],
            name="fk_bed_allocation_history_previous_bed_id_beds",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["staff_user_id"],
            ["users.id"],
            name="fk_bed_allocation_history_staff_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bed_allocation_history"),
    )
    op.create_index(
        "ix_bed_allocation_history_action",
        "bed_allocation_history",
        ["action"],
        unique=False,
    )
    op.create_index(
        "ix_bed_allocation_history_created_at",
        "bed_allocation_history",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_bed_allocation_history_created_at", table_name="bed_allocation_history")
    op.drop_index("ix_bed_allocation_history_action", table_name="bed_allocation_history")
    op.drop_table("bed_allocation_history")
    op.drop_index("ix_bed_waiting_list_status", table_name="bed_waiting_list")
    op.drop_index("ix_bed_waiting_list_required_department", table_name="bed_waiting_list")
    op.drop_index("ix_bed_waiting_list_patient_id", table_name="bed_waiting_list")
    op.drop_index("ix_bed_waiting_list_encounter_id", table_name="bed_waiting_list")
    op.drop_index("ix_bed_waiting_list_created_at", table_name="bed_waiting_list")
    op.drop_index("ix_bed_waiting_list_clinical_priority", table_name="bed_waiting_list")
    op.drop_table("bed_waiting_list")
    op.drop_column("encounters", "required_bed_category")
    op.drop_column("beds", "floor_or_ward")
    op.drop_column("beds", "bed_category")
