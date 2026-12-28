"""Add department active state, transfer dispatcher/notes, and role_permissions table.

Revision ID: 0011_admin_module_extensions
Revises: 0010_must_change_password
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0011_admin_module_extensions"
down_revision: str | None = "0010_must_change_password"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "departments",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "patient_transfers",
        sa.Column("assigned_dispatcher_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "patient_transfers",
        sa.Column("notes", sa.String(length=240), nullable=True),
    )
    op.create_foreign_key(
        "fk_patient_transfers_dispatcher_users",
        "patient_transfers",
        "users",
        ["assigned_dispatcher_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "role_permissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "emergency_coordinator",
                "physician",
                "triage_nurse",
                "ambulance_dispatcher",
                "supply_manager",
                "administrator",
                "patient",
                name="permission_role",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("permission_key", sa.String(length=80), nullable=False),
        sa.Column("is_allowed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("role", "permission_key", name="uq_role_permission_key"),
    )
    op.create_index("ix_role_permissions_role", "role_permissions", ["role"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_role_permissions_role", table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_constraint(
        "fk_patient_transfers_dispatcher_users", "patient_transfers", type_="foreignkey"
    )
    op.drop_column("patient_transfers", "notes")
    op.drop_column("patient_transfers", "assigned_dispatcher_id")
    op.drop_column("departments", "is_active")
