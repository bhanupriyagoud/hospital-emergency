"""Add beds, bed_holds, and encounter bed allocation columns.

Revision ID: 0003_bed_allocation_workflow
Revises: 0002_patients_and_encounters
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0003_bed_allocation_workflow"
down_revision: str | None = "0002_patients_and_encounters"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "beds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("bed_code", sa.String(length=32), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column("bed_type", sa.String(length=60), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "AVAILABLE",
                "HELD",
                "OCCUPIED",
                "MAINTENANCE",
                name="bed_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("current_encounter_id", sa.Uuid(), nullable=True),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["current_encounter_id"],
            ["encounters.id"],
            name="fk_beds_current_encounter_id_encounters",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_beds_department_id_departments",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_beds"),
        sa.UniqueConstraint(
            "current_encounter_id", name="uq_beds_current_encounter_id"
        ),
    )
    op.create_index("ix_beds_bed_code", "beds", ["bed_code"], unique=True)
    op.create_index("ix_beds_department", "beds", ["department"], unique=False)
    op.create_index("ix_beds_status", "beds", ["status"], unique=False)

    op.create_table(
        "bed_holds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("bed_id", sa.Uuid(), nullable=False),
        sa.Column("encounter_id", sa.Uuid(), nullable=False),
        sa.Column("held_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE",
                "CONFIRMED",
                "RELEASED",
                "EXPIRED",
                name="bed_hold_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["bed_id"],
            ["beds.id"],
            name="fk_bed_holds_bed_id_beds",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["encounter_id"],
            ["encounters.id"],
            name="fk_bed_holds_encounter_id_encounters",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["held_by_user_id"],
            ["users.id"],
            name="fk_bed_holds_held_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bed_holds"),
    )
    op.create_index("ix_bed_holds_bed_id", "bed_holds", ["bed_id"], unique=False)
    op.create_index(
        "ix_bed_holds_encounter_id", "bed_holds", ["encounter_id"], unique=False
    )
    op.create_index(
        "ix_bed_holds_expires_at", "bed_holds", ["expires_at"], unique=False
    )
    op.create_index("ix_bed_holds_status", "bed_holds", ["status"], unique=False)

    op.add_column(
        "encounters",
        sa.Column(
            "bed_requirement",
            sa.Enum(
                "UNDECIDED",
                "REQUIRED",
                "NOT_REQUIRED",
                name="bed_requirement",
                native_enum=False,
            ),
            nullable=False,
            server_default="UNDECIDED",
        ),
    )
    op.add_column(
        "encounters",
        sa.Column(
            "bed_allocation_status",
            sa.Enum(
                "NONE",
                "NOT_REQUIRED",
                "AWAITING_BED",
                "HELD",
                "ASSIGNED",
                "RELEASED",
                name="bed_allocation_status",
                native_enum=False,
            ),
            nullable=False,
            server_default="NONE",
        ),
    )
    op.add_column(
        "encounters",
        sa.Column("assigned_bed_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_encounters_assigned_bed_id_beds",
        "encounters",
        "beds",
        ["assigned_bed_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_encounters_bed_allocation_status",
        "encounters",
        ["bed_allocation_status"],
        unique=False,
    )
    op.create_index(
        "ix_encounters_bed_requirement",
        "encounters",
        ["bed_requirement"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_encounters_bed_requirement", table_name="encounters")
    op.drop_index("ix_encounters_bed_allocation_status", table_name="encounters")
    op.drop_constraint(
        "fk_encounters_assigned_bed_id_beds", "encounters", type_="foreignkey"
    )
    op.drop_column("encounters", "assigned_bed_id")
    op.drop_column("encounters", "bed_allocation_status")
    op.drop_column("encounters", "bed_requirement")
    op.drop_index("ix_bed_holds_status", table_name="bed_holds")
    op.drop_index("ix_bed_holds_expires_at", table_name="bed_holds")
    op.drop_index("ix_bed_holds_encounter_id", table_name="bed_holds")
    op.drop_index("ix_bed_holds_bed_id", table_name="bed_holds")
    op.drop_table("bed_holds")
    op.drop_index("ix_beds_status", table_name="beds")
    op.drop_index("ix_beds_department", table_name="beds")
    op.drop_index("ix_beds_bed_code", table_name="beds")
    op.drop_table("beds")
