"""Transactional Outbox service, locking worker & idempotent consumer helper (MED-12).

Delivery semantics:
- **At-least-once transport delivery:** An event committed inside the business
  transaction is guaranteed to be attempted until delivered (or marked FAILED after
  bounded exponential retries). If a worker crashes after publishing to the hub but
  before committing `delivery_status = DELIVERED`, the event may be redelivered after
  its lease expires.
- **Idempotent consumer processing:** Downstream consumers use `processed_events`
  with unique `(event_id, consumer_name)` so duplicate transport deliveries NEVER
  cause duplicate business effects.
"""

from collections.abc import Callable
from datetime import timedelta
import json
import logging
from typing import Any
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import get_clock
from app.models.enums import HospitalRole, OutboxDeliveryStatus
from app.models.outbox import OutboxEvent, ProcessedEvent
from app.services.events import event_hub, is_user_authorized_for_event

logger = logging.getLogger(__name__)

STALE_LOCK_SECONDS = 60
MAX_BACKOFF_SECONDS = 300


def _generate_event_id() -> str:
    return f"EVT-{uuid.uuid4().hex}"


def serialize_outbox_event(row: OutboxEvent) -> dict[str, Any]:
    """Convert an OutboxEvent row into its wire representation (no PII)."""
    try:
        payload = json.loads(row.payload_json)
    except json.JSONDecodeError:
        payload = {}
    return {
        "event_id": row.event_id,
        "event_type": row.event_type,
        "aggregate_type": row.aggregate_type,
        "aggregate_id": row.aggregate_id,
        "department": row.department,
        "secondary_department": row.secondary_department,
        "aggregate_version": row.aggregate_version,
        "timestamp": row.created_at.isoformat(),
        "payload": payload,
    }


def enqueue_outbox_event(
    db: Session,
    *,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str | uuid.UUID,
    department: str | None,
    payload: dict[str, Any],
    secondary_department: str | None = None,
    aggregate_version: int | None = None,
    event_id: str | None = None,
    max_attempts: int = 5,
) -> OutboxEvent:
    """Attach an outbox event to the caller's CURRENT DB transaction.

    IMPORTANT: Never commits and never publishes directly — if the surrounding
    business transaction rolls back, this outbox event rolls back atomically with it.
    """
    now = get_clock().now()
    row = OutboxEvent(
        event_id=event_id or _generate_event_id(),
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=str(aggregate_id),
        department=department,
        secondary_department=secondary_department,
        aggregate_version=aggregate_version,
        payload_json=json.dumps(payload, default=str),
        delivery_status=OutboxDeliveryStatus.PENDING,
        attempt_count=0,
        max_attempts=max_attempts,
        next_retry_at=now,
        created_at=now,
    )
    db.add(row)
    return row


def compute_backoff_seconds(attempt_count: int) -> int:
    """Bounded exponential backoff: 2, 4, 8, 16 ... capped at MAX_BACKOFF_SECONDS."""
    return min(2 ** max(1, attempt_count), MAX_BACKOFF_SECONDS)


def claim_and_deliver_batch(
    db: Session,
    *,
    worker_id: str,
    publisher: Callable[[dict[str, Any]], Any] | None = None,
    batch_size: int = 25,
) -> dict[str, int]:
    """Claim pending/due/stale outbox events safely and attempt delivery.

    Uses PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` so multiple concurrent workers
    never claim the same event row simultaneously.
    """
    publish_fn = publisher or event_hub.publish
    now = get_clock().now()
    stale_cutoff = now - timedelta(seconds=STALE_LOCK_SECONDS)

    stmt = (
        select(OutboxEvent)
        .where(
            or_(
                (
                    (OutboxEvent.delivery_status == OutboxDeliveryStatus.PENDING)
                    & (OutboxEvent.next_retry_at <= now)
                ),
                (
                    (OutboxEvent.delivery_status == OutboxDeliveryStatus.PROCESSING)
                    & (OutboxEvent.locked_at <= stale_cutoff)
                ),
            )
        )
        .order_by(OutboxEvent.created_at.asc(), OutboxEvent.id.asc())
        .limit(batch_size)
    )
    dialect_name = db.get_bind().dialect.name if db.get_bind() is not None else ""
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    claimed_rows = db.execute(stmt).scalars().all()
    if not claimed_rows:
        return {"claimed": 0, "delivered": 0, "retried": 0, "failed": 0}

    claimed_ids: list[uuid.UUID] = []
    for row in claimed_rows:
        row.delivery_status = OutboxDeliveryStatus.PROCESSING
        row.locked_by = worker_id
        row.locked_at = now
        claimed_ids.append(row.id)
    db.commit()

    delivered = 0
    retried = 0
    failed = 0
    for row_id in claimed_ids:
        row = db.execute(select(OutboxEvent).where(OutboxEvent.id == row_id)).scalar_one_or_none()
        if row is None or row.delivery_status != OutboxDeliveryStatus.PROCESSING:
            continue
        wire_event = serialize_outbox_event(row)
        try:
            publish_fn(wire_event)
        except Exception as exc:
            attempt = row.attempt_count + 1
            row.attempt_count = attempt
            row.last_error = f"{type(exc).__name__}: {str(exc)}"[:400]
            row.locked_by = None
            row.locked_at = None
            if attempt >= row.max_attempts:
                row.delivery_status = OutboxDeliveryStatus.FAILED
                failed += 1
            else:
                delay = compute_backoff_seconds(attempt)
                row.delivery_status = OutboxDeliveryStatus.PENDING
                row.next_retry_at = get_clock().now() + timedelta(seconds=delay)
                retried += 1
            db.commit()
            logger.warning(
                "Outbox delivery failed for %s (attempt %s/%s): %s",
                row.event_id,
                attempt,
                row.max_attempts,
                type(exc).__name__,
            )
            continue

        row.attempt_count += 1
        row.delivery_status = OutboxDeliveryStatus.DELIVERED
        row.delivered_at = get_clock().now()
        row.last_error = None
        row.locked_by = None
        row.locked_at = None
        db.commit()
        delivered += 1

    return {
        "claimed": len(claimed_ids),
        "delivered": delivered,
        "retried": retried,
        "failed": failed,
    }


def process_idempotent_event(
    db: Session,
    *,
    event_id: str,
    consumer_name: str,
    apply_effect: Callable[[Session], str | None],
) -> bool:
    """Execute a consumer's business effect at most ONCE per `(event_id, consumer_name)`.

    Returns True if applied now, False if skipped as a duplicate delivery.
    """
    existing = db.execute(
        select(ProcessedEvent.id).where(
            ProcessedEvent.event_id == event_id,
            ProcessedEvent.consumer_name == consumer_name,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return False

    try:
        marker = ProcessedEvent(
            event_id=event_id,
            consumer_name=consumer_name,
            processed_at=get_clock().now(),
        )
        db.add(marker)
        db.flush()
        summary = apply_effect(db)
        marker.effect_summary = summary[:240] if summary else None
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def list_replay_events_from_db(
    db: Session,
    *,
    last_event_id: str | None,
    role: HospitalRole,
    scoped_department: str | None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Replay durable events after `last_event_id` authorized for the subscriber."""
    if not last_event_id:
        return []
    anchor = db.execute(
        select(OutboxEvent).where(OutboxEvent.event_id == last_event_id)
    ).scalar_one_or_none()
    if anchor is None:
        return []
    rows = (
        db.execute(
            select(OutboxEvent)
            .where(
                or_(
                    OutboxEvent.created_at > anchor.created_at,
                    (
                        (OutboxEvent.created_at == anchor.created_at)
                        & (OutboxEvent.id != anchor.id)
                    ),
                )
            )
            .order_by(OutboxEvent.created_at.asc(), OutboxEvent.id.asc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    out: list[dict[str, Any]] = []
    for row in rows:
        if is_user_authorized_for_event(
            role=role,
            scoped_department=scoped_department,
            event_department=row.department,
            secondary_department=row.secondary_department,
        ):
            out.append(serialize_outbox_event(row))
    return out


def get_latest_event_id(
    db: Session,
    *,
    role: HospitalRole,
    scoped_department: str | None,
) -> str | None:
    rows = (
        db.execute(select(OutboxEvent).order_by(OutboxEvent.created_at.desc()).limit(50))
        .scalars()
        .all()
    )
    for row in rows:
        if is_user_authorized_for_event(
            role=role,
            scoped_department=scoped_department,
            event_department=row.department,
            secondary_department=row.secondary_department,
        ):
            return row.event_id
    return None


def get_outbox_stats(db: Session) -> dict[str, int]:
    """Return aggregate outbox status counts (Administrator only)."""
    counts = {
        s.value: int(
            db.execute(
                select(func.count(OutboxEvent.id)).where(
                    OutboxEvent.delivery_status == s
                )
            ).scalar_one()
        )
        for s in OutboxDeliveryStatus
    }
    counts["processed_markers"] = int(
        db.execute(select(func.count(ProcessedEvent.id))).scalar_one()
    )
    return counts
