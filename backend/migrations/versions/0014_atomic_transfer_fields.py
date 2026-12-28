"""Extend patient_transfers for atomic resource-bundle transfers (MED-06, MED-07).

Revision ID: 0014_atomic_transfer_fields
Revises: 0013_resource_bundles
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0014_atomic_transfer_fields"
down_revision: str | None = "0013_resource_bundles"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("patient_transfers") as batch:
        batch.add_column(sa.Column("encounter_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("patient_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("source_bed_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("source_bed_code", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("destination_bed_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("destination_bed_code", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("source_bundle_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("destination_bundle_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("requested_by_user_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("reason", sa.String(length=300), nullable=True))
        batch.add_column(sa.Column("failure_reason", sa.String(length=400), nullable=True))
        batch.add_column(sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True))

        batch.create_foreign_key(
            "fk_patient_transfers_encounter_id",
            "encounters",
            ["encounter_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_patient_transfers_patient_id",
            "patients",
            ["patient_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_patient_transfers_source_bed_id",
            "beds",
            ["source_bed_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_patient_transfers_destination_bed_id",
            "beds",
            ["destination_bed_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_patient_transfers_source_bundle_id",
            "resource_bundles",
            ["source_bundle_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_patient_transfers_destination_bundle_id",
            "resource_bundles",
            ["destination_bundle_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_patient_transfers_requested_by_user_id",
            "users",
            ["requested_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_patient_transfers_encounter_id", ["encounter_id"])
        batch.create_index("ix_patient_transfers_patient_id", ["patient_id"])


def downgrade() -> None:
    with op.batch_alter_table("patient_transfers") as batch:
        batch.drop_index("ix_patient_transfers_patient_id")
        batch.drop_index("ix_patient_transfers_encounter_id")
        batch.drop_constraint("fk_patient_transfers_requested_by_user_id", type_="foreignkey")
        batch.drop_constraint("fk_patient_transfers_destination_bundle_id", type_="foreignkey")
        batch.drop_constraint("fk_patient_transfers_source_bundle_id", type_="foreignkey")
        batch.drop_constraint("fk_patient_transfers_destination_bed_id", type_="foreignkey")
        batch.drop_constraint("fk_patient_transfers_source_bed_id", type_="foreignkey")
        batch.drop_constraint("fk_patient_transfers_patient_id", type_="foreignkey")
        batch.drop_constraint("fk_patient_transfers_encounter_id", type_="foreignkey")
        batch.drop_column("failed_at")
        batch.drop_column("completed_at")
        batch.drop_column("failure_reason")
        batch.drop_column("reason")
        batch.drop_column("requested_by_user_id")
        batch.drop_column("destination_bundle_id")
        batch.drop_column("source_bundle_id")
        batch.drop_column("destination_bed_code")
        batch.drop_column("destination_bed_id")
        batch.drop_column("source_bed_code")
        batch.drop_column("source_bed_id")
        batch.drop_column("patient_id")
        batch.drop_column("encounter_id")
