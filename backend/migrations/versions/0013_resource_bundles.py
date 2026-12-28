"""Add resource_bundles and resource_bundle_items with partial unique active-reservation index.

Revision ID: 0013_resource_bundles
Revises: 0012_med_group1
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0013_resource_bundles"
down_revision: str | None = "0012_med_group1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "resource_bundles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("bundle_code", sa.String(length=40), nullable=False),
        sa.Column("encounter_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("required_bed_category", sa.String(length=60), nullable=True),
        sa.Column("required_equipment_categories", sa.String(length=240), nullable=True),
        sa.Column("required_staff_role", sa.String(length=60), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "requested",
                "held",
                "confirmed",
                "expired",
                "cancelled",
                name="resource_hold_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["encounter_id"], ["encounters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resource_bundles_bundle_code", "resource_bundles", ["bundle_code"], unique=True)
    op.create_index("ix_resource_bundles_encounter_id", "resource_bundles", ["encounter_id"])
    op.create_index("ix_resource_bundles_patient_id", "resource_bundles", ["patient_id"])
    op.create_index("ix_resource_bundles_department", "resource_bundles", ["department"])
    op.create_index("ix_resource_bundles_status", "resource_bundles", ["status"])
    op.create_index("ix_resource_bundles_expires_at", "resource_bundles", ["expires_at"])

    op.create_table(
        "resource_bundle_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("bundle_id", sa.Uuid(), nullable=False),
        sa.Column("resource_type", sa.String(length=24), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("resource_code", sa.String(length=60), nullable=False),
        sa.Column("resource_label", sa.String(length=160), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["bundle_id"], ["resource_bundles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resource_bundle_items_bundle_id", "resource_bundle_items", ["bundle_id"])
    op.create_index("ix_resource_bundle_items_resource_type", "resource_bundle_items", ["resource_type"])
    op.create_index("ix_resource_bundle_items_resource_id", "resource_bundle_items", ["resource_id"])
    op.create_index(
        "uq_active_resource_reservation",
        "resource_bundle_items",
        ["resource_type", "resource_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
        sqlite_where=sa.text("is_active = 1"),
    )


def downgrade() -> None:
    op.drop_index("uq_active_resource_reservation", table_name="resource_bundle_items")
    op.drop_index("ix_resource_bundle_items_resource_id", table_name="resource_bundle_items")
    op.drop_index("ix_resource_bundle_items_resource_type", table_name="resource_bundle_items")
    op.drop_index("ix_resource_bundle_items_bundle_id", table_name="resource_bundle_items")
    op.drop_table("resource_bundle_items")
    op.drop_index("ix_resource_bundles_expires_at", table_name="resource_bundles")
    op.drop_index("ix_resource_bundles_status", table_name="resource_bundles")
    op.drop_index("ix_resource_bundles_department", table_name="resource_bundles")
    op.drop_index("ix_resource_bundles_patient_id", table_name="resource_bundles")
    op.drop_index("ix_resource_bundles_encounter_id", table_name="resource_bundles")
    op.drop_index("ix_resource_bundles_bundle_code", table_name="resource_bundles")
    op.drop_table("resource_bundles")
