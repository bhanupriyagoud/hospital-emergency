"""Add staff roster, approval, availability, department & shift fields to users table.

Revision ID: 0007_staff_management_fields
Revises: 0006_equipment_images_metadata
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0007_staff_management_fields"
down_revision: str | None = "0006_equipment_images_metadata"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("staff_code", sa.String(length=32), nullable=True))
    op.add_column("users", sa.Column("department", sa.String(length=120), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "approval_status",
            sa.Enum("PENDING", "APPROVED", "REJECTED", name="staff_approval_status", native_enum=False),
            nullable=False,
            server_default="APPROVED",
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "availability_status",
            sa.Enum(
                "ON_DUTY",
                "AVAILABLE",
                "ON_BREAK",
                "OFF_DUTY",
                "UNAVAILABLE",
                name="staff_availability_status",
                native_enum=False,
            ),
            nullable=False,
            server_default="OFF_DUTY",
        ),
    )
    op.add_column("users", sa.Column("shift_details", sa.String(length=120), nullable=True))
    op.add_column("users", sa.Column("approved_by_user_id", sa.Uuid(), nullable=True))
    op.add_column("users", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))

    op.create_foreign_key(
        "fk_users_approved_by_user_id_users",
        "users",
        "users",
        ["approved_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_users_staff_code", "users", ["staff_code"], unique=True)
    op.create_index("ix_users_department", "users", ["department"], unique=False)
    op.create_index("ix_users_approval_status", "users", ["approval_status"], unique=False)
    op.create_index("ix_users_availability_status", "users", ["availability_status"], unique=False)

    # Backfill unique staff_code for existing registered users without duplicates.
    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id FROM users WHERE staff_code IS NULL ORDER BY created_at")
    ).fetchall()
    for idx, (user_id,) in enumerate(rows, start=1):
        conn.execute(
            sa.text("UPDATE users SET staff_code = :code WHERE id = :uid"),
            {"code": f"STF-2026-{idx:04d}", "uid": user_id},
        )


def downgrade() -> None:
    op.drop_index("ix_users_availability_status", table_name="users")
    op.drop_index("ix_users_approval_status", table_name="users")
    op.drop_index("ix_users_department", table_name="users")
    op.drop_index("ix_users_staff_code", table_name="users")
    op.drop_constraint("fk_users_approved_by_user_id_users", "users", type_="foreignkey")
    op.drop_column("users", "approved_at")
    op.drop_column("users", "approved_by_user_id")
    op.drop_column("users", "shift_details")
    op.drop_column("users", "availability_status")
    op.drop_column("users", "approval_status")
    op.drop_column("users", "department")
    op.drop_column("users", "staff_code")
