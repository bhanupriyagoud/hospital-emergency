"""Initial database schema for auth, sessions, and hospital operations.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.String(length=80), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "EMERGENCY_COORDINATOR",
                "PHYSICIAN",
                "TRIAGE_NURSE",
                "AMBULANCE_DISPATCHER",
                "SUPPLY_MANAGER",
                "ADMINISTRATOR",
                name="hospital_role",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("remember_me", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_auth_sessions_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_auth_sessions"),
    )
    op.create_index(
        "ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"], unique=False
    )
    op.create_index(
        "ix_auth_sessions_token_hash", "auth_sessions", ["token_hash"], unique=True
    )
    op.create_index(
        "ix_auth_sessions_user_id", "auth_sessions", ["user_id"], unique=False
    )

    op.create_table(
        "departments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("total_beds", sa.Integer(), nullable=False),
        sa.Column("occupied_beds", sa.Integer(), nullable=False),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_departments"),
        sa.UniqueConstraint("code", name="uq_departments_code"),
        sa.UniqueConstraint("name", name="uq_departments_name"),
    )

    op.create_table(
        "equipment_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("available_count", sa.Integer(), nullable=False),
        sa.Column("in_use_count", sa.Integer(), nullable=False),
        sa.Column("maintenance_count", sa.Integer(), nullable=False),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_equipment_items"),
        sa.UniqueConstraint("name", name="uq_equipment_items_name"),
    )

    op.create_table(
        "staff_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("role_name", sa.String(length=120), nullable=False),
        sa.Column("unit", sa.String(length=100), nullable=False),
        sa.Column("on_duty_count", sa.Integer(), nullable=False),
        sa.Column("total_count", sa.Integer(), nullable=False),
        sa.Column("on_break_count", sa.Integer(), nullable=False),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_staff_groups"),
        sa.UniqueConstraint("role_name", name="uq_staff_groups_role_name"),
    )

    op.create_table(
        "emergency_cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_code", sa.String(length=32), nullable=False),
        sa.Column(
            "priority",
            sa.Enum("P1", "P2", "P3", "P4", name="priority_level", native_enum=False),
            nullable=False,
        ),
        sa.Column("complaint", sa.String(length=240), nullable=False),
        sa.Column("zone", sa.String(length=80), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "INCOMING_EMS",
                "TRIAGED",
                "AWAITING_BED",
                "IN_TREATMENT",
                "DISCHARGED",
                "TRANSFERRED",
                name="case_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("assigned_role", sa.String(length=120), nullable=False),
        sa.Column("arrived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_emergency_cases_department_id_departments",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_emergency_cases"),
    )
    op.create_index(
        "ix_emergency_cases_case_code", "emergency_cases", ["case_code"], unique=True
    )
    op.create_index(
        "ix_emergency_cases_priority", "emergency_cases", ["priority"], unique=False
    )
    op.create_index(
        "ix_emergency_cases_status", "emergency_cases", ["status"], unique=False
    )

    op.create_table(
        "patient_transfers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transfer_code", sa.String(length=32), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=True),
        sa.Column(
            "direction",
            sa.Enum(
                "INCOMING", "OUTGOING", name="transfer_direction", native_enum=False
            ),
            nullable=False,
        ),
        sa.Column("from_unit", sa.String(length=120), nullable=False),
        sa.Column("to_unit", sa.String(length=120), nullable=False),
        sa.Column(
            "priority",
            sa.Enum(
                "P1", "P2", "P3", "P4", name="transfer_priority", native_enum=False
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "IN_TRANSIT",
                "COMPLETED",
                "CANCELLED",
                name="transfer_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["emergency_cases.id"],
            name="fk_patient_transfers_case_id_emergency_cases",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_patient_transfers"),
    )
    op.create_index(
        "ix_patient_transfers_status", "patient_transfers", ["status"], unique=False
    )
    op.create_index(
        "ix_patient_transfers_transfer_code",
        "patient_transfers",
        ["transfer_code"],
        unique=True,
    )

    op.create_table(
        "operational_activity",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("summary", sa.String(length=300), nullable=False),
        sa.Column("actor_role", sa.String(length=120), nullable=False),
        sa.Column(
            "tone",
            sa.Enum(
                "CRITICAL",
                "WARNING",
                "SUCCESS",
                "INFO",
                name="activity_tone",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_operational_activity_actor_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_operational_activity"),
    )
    op.create_index(
        "ix_operational_activity_created_at",
        "operational_activity",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_operational_activity_created_at", table_name="operational_activity")
    op.drop_table("operational_activity")
    op.drop_index("ix_patient_transfers_transfer_code", table_name="patient_transfers")
    op.drop_index("ix_patient_transfers_status", table_name="patient_transfers")
    op.drop_table("patient_transfers")
    op.drop_index("ix_emergency_cases_status", table_name="emergency_cases")
    op.drop_index("ix_emergency_cases_priority", table_name="emergency_cases")
    op.drop_index("ix_emergency_cases_case_code", table_name="emergency_cases")
    op.drop_table("emergency_cases")
    op.drop_table("staff_groups")
    op.drop_table("equipment_items")
    op.drop_table("departments")
    op.drop_index("ix_auth_sessions_user_id", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_token_hash", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_expires_at", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_index("ix_users_username", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
