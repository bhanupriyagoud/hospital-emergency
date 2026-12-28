"""Add encounters.version, priority_change_records, and supervisor_override_audits.

Revision ID: 0012_med_group1
Revises: 0011_admin_module_extensions
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0012_med_group1"
down_revision: str | None = "0011_admin_module_extensions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "encounters",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )

    op.create_table(
        "priority_change_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("encounter_id", sa.Uuid(), nullable=False),
        sa.Column(
            "old_priority",
            sa.Enum("P1", "P2", "P3", "P4", name="priority_change_old", native_enum=False),
            nullable=False,
        ),
        sa.Column(
            "new_priority",
            sa.Enum("P1", "P2", "P3", "P4", name="priority_change_new", native_enum=False),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("changed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["encounter_id"], ["encounters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["changed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_priority_change_records_encounter_id", "priority_change_records", ["encounter_id"])
    op.create_index("ix_priority_change_records_changed_at", "priority_change_records", ["changed_at"])

    op.create_table(
        "supervisor_override_audits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("supervisor_user_id", sa.Uuid(), nullable=True),
        sa.Column("target_resource_type", sa.String(length=40), nullable=False),
        sa.Column("target_resource_id", sa.Uuid(), nullable=False),
        sa.Column("target_resource_code", sa.String(length=40), nullable=False),
        sa.Column("requested_action", sa.String(length=60), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("outcome", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["supervisor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_supervisor_override_audits_supervisor_user_id", "supervisor_override_audits", ["supervisor_user_id"])
    op.create_index("ix_supervisor_override_audits_target_resource_id", "supervisor_override_audits", ["target_resource_id"])
    op.create_index("ix_supervisor_override_audits_created_at", "supervisor_override_audits", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_supervisor_override_audits_created_at", table_name="supervisor_override_audits")
    op.drop_index("ix_supervisor_override_audits_target_resource_id", table_name="supervisor_override_audits")
    op.drop_index("ix_supervisor_override_audits_supervisor_user_id", table_name="supervisor_override_audits")
    op.drop_table("supervisor_override_audits")
    op.drop_index("ix_priority_change_records_changed_at", table_name="priority_change_records")
    op.drop_index("ix_priority_change_records_encounter_id", table_name="priority_change_records")
    op.drop_table("priority_change_records")
    op.drop_column("encounters", "version")
