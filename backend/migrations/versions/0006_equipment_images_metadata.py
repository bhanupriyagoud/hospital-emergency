"""Add image_url, usage_description, and last_maintenance_date to equipment tables.

Revision ID: 0006_equipment_images_metadata
Revises: 0005_full_equipment_management
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0006_equipment_images_metadata"
down_revision: str | None = "0005_full_equipment_management"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "equipment_categories",
        sa.Column("image_url", sa.String(length=300), nullable=True),
    )
    op.add_column(
        "equipment_categories",
        sa.Column("usage_description", sa.String(length=400), nullable=True),
    )
    op.add_column(
        "equipment_devices",
        sa.Column("last_maintenance_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "equipment_devices",
        sa.Column("image_url", sa.String(length=300), nullable=True),
    )
    op.add_column(
        "equipment_devices",
        sa.Column("usage_description", sa.String(length=400), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("equipment_devices", "usage_description")
    op.drop_column("equipment_devices", "image_url")
    op.drop_column("equipment_devices", "last_maintenance_date")
    op.drop_column("equipment_categories", "usage_description")
    op.drop_column("equipment_categories", "image_url")
