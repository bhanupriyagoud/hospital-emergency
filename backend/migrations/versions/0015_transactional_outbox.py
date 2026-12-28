"""Add outbox_events and processed_events tables for reliable delivery (MED-09, MED-12).

Revision ID: 0015_transactional_outbox
Revises: 0014_atomic_transfer_fields
Create Date: 2026-12-24
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0015_transactional_outbox"
down_revision: str | None = "0014_atomic_transfer_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("aggregate_type", sa.String(length=40), nullable=False),
        sa.Column("aggregate_id", sa.String(length=64), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=True),
        sa.Column("secondary_department", sa.String(length=120), nullable=True),
        sa.Column("aggregate_version", sa.Integer(), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column(
            "delivery_status",
            sa.Enum(
                "pending",
                "processing",
                "delivered",
                "failed",
                name="outbox_delivery_status",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error", sa.String(length=400), nullable=True),
        sa.Column("locked_by", sa.String(length=80), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_outbox_events_event_id", "outbox_events", ["event_id"], unique=True)
    op.create_index("ix_outbox_events_event_type", "outbox_events", ["event_type"])
    op.create_index("ix_outbox_events_aggregate_type", "outbox_events", ["aggregate_type"])
    op.create_index("ix_outbox_events_aggregate_id", "outbox_events", ["aggregate_id"])
    op.create_index("ix_outbox_events_department", "outbox_events", ["department"])
    op.create_index("ix_outbox_events_secondary_department", "outbox_events", ["secondary_department"])
    op.create_index("ix_outbox_events_delivery_status", "outbox_events", ["delivery_status"])
    op.create_index("ix_outbox_events_next_retry_at", "outbox_events", ["next_retry_at"])
    op.create_index("ix_outbox_events_created_at", "outbox_events", ["created_at"])

    op.create_table(
        "processed_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("consumer_name", sa.String(length=80), nullable=False),
        sa.Column("effect_summary", sa.String(length=240), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "consumer_name", name="uq_processed_event_consumer"),
    )
    op.create_index("ix_processed_events_event_id", "processed_events", ["event_id"])
    op.create_index("ix_processed_events_consumer_name", "processed_events", ["consumer_name"])


def downgrade() -> None:
    op.drop_index("ix_processed_events_consumer_name", table_name="processed_events")
    op.drop_index("ix_processed_events_event_id", table_name="processed_events")
    op.drop_table("processed_events")
    op.drop_index("ix_outbox_events_created_at", table_name="outbox_events")
    op.drop_index("ix_outbox_events_next_retry_at", table_name="outbox_events")
    op.drop_index("ix_outbox_events_delivery_status", table_name="outbox_events")
    op.drop_index("ix_outbox_events_secondary_department", table_name="outbox_events")
    op.drop_index("ix_outbox_events_department", table_name="outbox_events")
    op.drop_index("ix_outbox_events_aggregate_id", table_name="outbox_events")
    op.drop_index("ix_outbox_events_aggregate_type", table_name="outbox_events")
    op.drop_index("ix_outbox_events_event_type", table_name="outbox_events")
    op.drop_index("ix_outbox_events_event_id", table_name="outbox_events")
    op.drop_table("outbox_events")
