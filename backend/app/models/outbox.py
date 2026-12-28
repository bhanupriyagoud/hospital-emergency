"""Transactional outbox and consumer deduplication models (MED-09, MED-12)."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    DateTime,
    Enum,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import OutboxDeliveryStatus


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class OutboxEvent(Base):
    """Durable operational event committed atomically with business state changes.

    Guarantees at-least-once delivery via background worker polling with
    PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` claiming and exponential backoff.
    """

    __tablename__ = "outbox_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    event_id: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    department: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    # Optional secondary department (e.g. destination_department on inter-dept transfers)
    secondary_department: Mapped[str | None] = mapped_column(
        String(120), index=True, nullable=True
    )
    aggregate_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_status: Mapped[OutboxDeliveryStatus] = mapped_column(
        Enum(OutboxDeliveryStatus, name="outbox_delivery_status", native_enum=False),
        index=True,
        nullable=False,
        default=OutboxDeliveryStatus.PENDING,
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    next_retry_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
    last_error: Mapped[str | None] = mapped_column(String(400), nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class ProcessedEvent(Base):
    """Idempotency log preventing duplicate business effects under at-least-once delivery."""

    __tablename__ = "processed_events"
    __table_args__ = (
        UniqueConstraint("event_id", "consumer_name", name="uq_processed_event_consumer"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    event_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    consumer_name: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    effect_summary: Mapped[str | None] = mapped_column(String(240), nullable=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
