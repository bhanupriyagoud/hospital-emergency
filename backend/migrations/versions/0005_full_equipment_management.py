"""Add medical equipment tracking, assignments, maintenance, consumables, and audit history.

Revision ID: 0005_full_equipment_management
Revises: 0004_full_bed_management
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0005_full_equipment_management"
down_revision: str | None = "0004_full_bed_management"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "encounters",
        sa.Column("required_equipment", sa.String(length=240), nullable=True),
    )

    op.create_table(
        "equipment_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=240), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_equipment_categories"),
        sa.UniqueConstraint("name", name="uq_equipment_categories_name"),
    )
    op.create_index(
        "ix_equipment_categories_name",
        "equipment_categories",
        ["name"],
        unique=True,
    )

    op.create_table(
        "equipment_devices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("equipment_code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("equipment_type", sa.String(length=80), nullable=False),
        sa.Column("manufacturer", sa.String(length=120), nullable=True),
        sa.Column("model_number", sa.String(length=120), nullable=True),
        sa.Column("serial_number", sa.String(length=120), nullable=True),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column("location", sa.String(length=120), nullable=False),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("warranty_expiry_date", sa.Date(), nullable=True),
        sa.Column("maintenance_due_date", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "AVAILABLE",
                "IN_USE",
                "RESERVED",
                "UNDER_MAINTENANCE",
                "PENDING_INSPECTION",
                "UNAVAILABLE",
                name="equipment_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["equipment_categories.id"],
            name="fk_equipment_devices_category_id_equipment_categories",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_equipment_devices_department_id_departments",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_equipment_devices"),
        sa.UniqueConstraint("equipment_code", name="uq_equipment_devices_equipment_code"),
        sa.UniqueConstraint("serial_number", name="uq_equipment_devices_serial_number"),
    )
    op.create_index("ix_equipment_devices_category", "equipment_devices", ["category"], unique=False)
    op.create_index("ix_equipment_devices_department", "equipment_devices", ["department"], unique=False)
    op.create_index("ix_equipment_devices_equipment_code", "equipment_devices", ["equipment_code"], unique=True)
    op.create_index("ix_equipment_devices_maintenance_due_date", "equipment_devices", ["maintenance_due_date"], unique=False)
    op.create_index("ix_equipment_devices_status", "equipment_devices", ["status"], unique=False)

    op.create_table(
        "equipment_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column(
            "target_type",
            sa.Enum(
                "PATIENT",
                "DEPARTMENT",
                "LOCATION",
                name="equipment_assignment_target",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("patient_id", sa.Uuid(), nullable=True),
        sa.Column("encounter_id", sa.Uuid(), nullable=True),
        sa.Column("patient_code", sa.String(length=32), nullable=True),
        sa.Column("patient_name", sa.String(length=160), nullable=True),
        sa.Column("target_department", sa.String(length=120), nullable=True),
        sa.Column("target_location", sa.String(length=120), nullable=True),
        sa.Column("assigned_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_by_name", sa.String(length=160), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expected_return_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.String(length=400), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE",
                "RETURNED",
                "CANCELLED",
                name="equipment_assignment_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("returned_by_name", sa.String(length=160), nullable=True),
        sa.Column("return_notes", sa.String(length=400), nullable=True),
        sa.Column("inspected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("inspected_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("inspected_by_name", sa.String(length=160), nullable=True),
        sa.Column("cleaning_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("safety_check_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(
            ["assigned_by_user_id"],
            ["users.id"],
            name="fk_equipment_assignments_assigned_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["equipment_devices.id"],
            name="fk_equipment_assignments_device_id_equipment_devices",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["encounter_id"],
            ["encounters.id"],
            name="fk_equipment_assignments_encounter_id_encounters",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["inspected_by_user_id"],
            ["users.id"],
            name="fk_equipment_assignments_inspected_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name="fk_equipment_assignments_patient_id_patients",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["returned_by_user_id"],
            ["users.id"],
            name="fk_equipment_assignments_returned_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_equipment_assignments"),
    )
    op.create_index("ix_equipment_assignments_assigned_at", "equipment_assignments", ["assigned_at"], unique=False)
    op.create_index("ix_equipment_assignments_device_id", "equipment_assignments", ["device_id"], unique=False)
    op.create_index("ix_equipment_assignments_status", "equipment_assignments", ["status"], unique=False)

    op.create_table(
        "equipment_maintenance_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column(
            "maintenance_type",
            sa.Enum(
                "PREVENTIVE",
                "FAULT_REPAIR",
                "CALIBRATION",
                "INSPECTION",
                name="maintenance_type",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("technician_name", sa.String(length=120), nullable=False),
        sa.Column("scheduled_date", sa.Date(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "SCHEDULED",
                "IN_PROGRESS",
                "COMPLETED",
                "CANCELLED",
                name="maintenance_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("resolution_notes", sa.String(length=500), nullable=True),
        sa.Column("reported_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reported_by_name", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["equipment_devices.id"],
            name="fk_equipment_maintenance_records_device_id_equipment_devices",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reported_by_user_id"],
            ["users.id"],
            name="fk_equipment_maintenance_records_reported_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_equipment_maintenance_records"),
    )
    op.create_index("ix_equipment_maintenance_records_created_at", "equipment_maintenance_records", ["created_at"], unique=False)
    op.create_index("ix_equipment_maintenance_records_device_id", "equipment_maintenance_records", ["device_id"], unique=False)
    op.create_index("ix_equipment_maintenance_records_status", "equipment_maintenance_records", ["status"], unique=False)

    op.create_table(
        "consumable_stock_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("item_code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("unit", sa.String(length=40), nullable=False),
        sa.Column("available_quantity", sa.Integer(), nullable=False),
        sa.Column("minimum_stock_level", sa.Integer(), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("supplier_name", sa.String(length=160), nullable=True),
        sa.Column("supplier_contact", sa.String(length=120), nullable=True),
        sa.Column("is_synthetic_seed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("available_quantity >= 0", name="non_negative_available_qty"),
        sa.CheckConstraint("minimum_stock_level >= 0", name="non_negative_min_stock"),
        sa.PrimaryKeyConstraint("id", name="pk_consumable_stock_items"),
        sa.UniqueConstraint("item_code", name="uq_consumable_stock_items_item_code"),
    )
    op.create_index("ix_consumable_stock_items_category", "consumable_stock_items", ["category"], unique=False)
    op.create_index("ix_consumable_stock_items_department", "consumable_stock_items", ["department"], unique=False)
    op.create_index("ix_consumable_stock_items_item_code", "consumable_stock_items", ["item_code"], unique=True)

    op.create_table(
        "equipment_audit_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("equipment_code", sa.String(length=40), nullable=False),
        sa.Column("equipment_name", sa.String(length=160), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("previous_status", sa.String(length=40), nullable=True),
        sa.Column("new_status", sa.String(length=40), nullable=True),
        sa.Column("details", sa.String(length=500), nullable=False),
        sa.Column("staff_user_id", sa.Uuid(), nullable=True),
        sa.Column("staff_name", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["equipment_devices.id"],
            name="fk_equipment_audit_history_device_id_equipment_devices",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["staff_user_id"],
            ["users.id"],
            name="fk_equipment_audit_history_staff_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_equipment_audit_history"),
    )
    op.create_index("ix_equipment_audit_history_created_at", "equipment_audit_history", ["created_at"], unique=False)
    op.create_index("ix_equipment_audit_history_device_id", "equipment_audit_history", ["device_id"], unique=False)
    op.create_index("ix_equipment_audit_history_equipment_code", "equipment_audit_history", ["equipment_code"], unique=False)
    op.create_index("ix_equipment_audit_history_event_type", "equipment_audit_history", ["event_type"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_equipment_audit_history_event_type", table_name="equipment_audit_history")
    op.drop_index("ix_equipment_audit_history_equipment_code", table_name="equipment_audit_history")
    op.drop_index("ix_equipment_audit_history_device_id", table_name="equipment_audit_history")
    op.drop_index("ix_equipment_audit_history_created_at", table_name="equipment_audit_history")
    op.drop_table("equipment_audit_history")

    op.drop_index("ix_consumable_stock_items_item_code", table_name="consumable_stock_items")
    op.drop_index("ix_consumable_stock_items_department", table_name="consumable_stock_items")
    op.drop_index("ix_consumable_stock_items_category", table_name="consumable_stock_items")
    op.drop_table("consumable_stock_items")

    op.drop_index("ix_equipment_maintenance_records_status", table_name="equipment_maintenance_records")
    op.drop_index("ix_equipment_maintenance_records_device_id", table_name="equipment_maintenance_records")
    op.drop_index("ix_equipment_maintenance_records_created_at", table_name="equipment_maintenance_records")
    op.drop_table("equipment_maintenance_records")

    op.drop_index("ix_equipment_assignments_status", table_name="equipment_assignments")
    op.drop_index("ix_equipment_assignments_device_id", table_name="equipment_assignments")
    op.drop_index("ix_equipment_assignments_assigned_at", table_name="equipment_assignments")
    op.drop_table("equipment_assignments")

    op.drop_index("ix_equipment_devices_status", table_name="equipment_devices")
    op.drop_index("ix_equipment_devices_maintenance_due_date", table_name="equipment_devices")
    op.drop_index("ix_equipment_devices_equipment_code", table_name="equipment_devices")
    op.drop_index("ix_equipment_devices_department", table_name="equipment_devices")
    op.drop_index("ix_equipment_devices_category", table_name="equipment_devices")
    op.drop_table("equipment_devices")

    op.drop_index("ix_equipment_categories_name", table_name="equipment_categories")
    op.drop_table("equipment_categories")

    op.drop_column("encounters", "required_equipment")
