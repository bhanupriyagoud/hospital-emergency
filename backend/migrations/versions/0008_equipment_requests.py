"""Add equipment_requests table for interactive gallery request/approval/assign/return workflow.

Revision ID: 0008_equipment_requests
Revises: 0007_staff_management_fields
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0008_equipment_requests"
down_revision: str | None = "0007_staff_management_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "equipment_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_code", sa.String(length=40), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("patient_code", sa.String(length=40), nullable=True),
        sa.Column("encounter_id", sa.Uuid(), nullable=True),
        sa.Column("purpose", sa.String(length=400), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "APPROVED",
                "REJECTED",
                "ASSIGNED",
                "RETURNED",
                "CANCELLED",
                name="equipment_request_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("requested_by_name", sa.String(length=160), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_by_name", sa.String(length=160), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.String(length=300), nullable=True),
        sa.Column("assigned_device_codes", sa.String(length=500), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("requested_quantity >= 1", name="positive_requested_qty"),
        sa.ForeignKeyConstraint(
            ["encounter_id"],
            ["encounters.id"],
            name="fk_equipment_requests_encounter_id_encounters",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name="fk_equipment_requests_requested_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"],
            ["users.id"],
            name="fk_equipment_requests_reviewed_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_equipment_requests"),
        sa.UniqueConstraint("request_code", name="uq_equipment_requests_request_code"),
    )
    op.create_index("ix_equipment_requests_category", "equipment_requests", ["category"], unique=False)
    op.create_index("ix_equipment_requests_created_at", "equipment_requests", ["created_at"], unique=False)
    op.create_index("ix_equipment_requests_department", "equipment_requests", ["department"], unique=False)
    op.create_index("ix_equipment_requests_request_code", "equipment_requests", ["request_code"], unique=True)
    op.create_index("ix_equipment_requests_requested_by_user_id", "equipment_requests", ["requested_by_user_id"], unique=False)
    op.create_index("ix_equipment_requests_status", "equipment_requests", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_equipment_requests_status", table_name="equipment_requests")
    op.drop_index("ix_equipment_requests_requested_by_user_id", table_name="equipment_requests")
    op.drop_index("ix_equipment_requests_request_code", table_name="equipment_requests")
    op.drop_index("ix_equipment_requests_department", table_name="equipment_requests")
    op.drop_index("ix_equipment_requests_created_at", table_name="equipment_requests")
    op.drop_index("ix_equipment_requests_category", table_name="equipment_requests")
    op.drop_table("equipment_requests")
