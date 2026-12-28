"""Thread-safe in-process SSE event hub with RBAC, department scoping & bounded queues (MED-09)."""

import asyncio
from collections import deque
from dataclasses import dataclass, field
import json
import threading
from typing import Any
import uuid

from app.models.enums import HospitalRole

GLOBAL_EVENT_ROLES: frozenset[HospitalRole] = frozenset(
    {HospitalRole.ADMINISTRATOR, HospitalRole.EMERGENCY_COORDINATOR}
)

MAX_SUBSCRIBER_QUEUE = 100
REPLAY_BUFFER_SIZE = 500


def is_user_authorized_for_event(
    *,
    role: HospitalRole,
    scoped_department: str | None,
    event_department: str | None,
    secondary_department: str | None = None,
) -> bool:
    """Return True only when a user is permitted to see an event's department scope."""
    if role == HospitalRole.PATIENT:
        return False
    if role in GLOBAL_EVENT_ROLES or not scoped_department:
        return True
    # Events with no department scope are restricted to global roles.
    if not event_department and not secondary_department:
        return False
    user_dept = scoped_department.strip().lower()
    if event_department and event_department.strip().lower() == user_dept:
        return True
    if secondary_department and secondary_department.strip().lower() == user_dept:
        return True
    return False


def format_sse_message(event_name: str, data: dict[str, Any], event_id: str | None = None) -> str:
    """Format a standards-compliant Server-Sent Events frame."""
    lines: list[str] = []
    if event_id:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event_name}")
    lines.append(f"data: {json.dumps(data, default=str)}")
    return "\n".join(lines) + "\n\n"


@dataclass
class _Subscriber:
    id: str
    role: HospitalRole
    scoped_department: str | None
    loop: asyncio.AbstractEventLoop
    queue: asyncio.Queue[dict[str, Any]] = field(
        default_factory=lambda: asyncio.Queue(maxsize=MAX_SUBSCRIBER_QUEUE)
    )


class RealTimeEventHub:
    """Bounded fan-out hub for SSE subscribers with safe disconnect cleanup."""

    def __init__(self, replay_size: int = REPLAY_BUFFER_SIZE) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[str, _Subscriber] = {}
        self._recent: deque[dict[str, Any]] = deque(maxlen=replay_size)

    def subscribe(
        self,
        *,
        role: HospitalRole,
        scoped_department: str | None,
        loop: asyncio.AbstractEventLoop,
    ) -> tuple[str, asyncio.Queue[dict[str, Any]]]:
        sub_id = str(uuid.uuid4())
        sub = _Subscriber(
            id=sub_id,
            role=role,
            scoped_department=scoped_department.strip().lower() if scoped_department else None,
            loop=loop,
        )
        with self._lock:
            self._subscribers[sub_id] = sub
        return sub_id, sub.queue

    def unsubscribe(self, sub_id: str) -> None:
        with self._lock:
            self._subscribers.pop(sub_id, None)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def publish(self, event: dict[str, Any]) -> int:
        """Fan out a committed event to all authorized subscribers without blocking.

        Uses bounded queues: slow clients never cause unbounded memory growth; when full,
        the oldest frame is evicted and a `resync` marker instructs the client to fetch
        an authoritative snapshot.
        """
        with self._lock:
            self._recent.append(event)
            subs = list(self._subscribers.values())

        delivered = 0
        event_dept = event.get("department")
        sec_dept = event.get("secondary_department")
        for sub in subs:
            if not is_user_authorized_for_event(
                role=sub.role,
                scoped_department=sub.scoped_department,
                event_department=event_dept,
                secondary_department=sec_dept,
            ):
                continue

            def _enqueue(q: asyncio.Queue[dict[str, Any]] = sub.queue, ev: dict[str, Any] = event) -> None:
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                    ev_to_put = {
                        "event_id": ev.get("event_id"),
                        "event_type": "resync.required",
                        "department": ev.get("department"),
                        "timestamp": ev.get("timestamp"),
                        "payload": {"reason": "queue_overflow"},
                    }
                else:
                    ev_to_put = ev
                try:
                    q.put_nowait(ev_to_put)
                except asyncio.QueueFull:
                    pass

            try:
                sub.loop.call_soon_threadsafe(_enqueue)
                delivered += 1
            except RuntimeError:
                # Loop already closed during shutdown; drop cleanly.
                self.unsubscribe(sub.id)
        return delivered

    def get_recent_since(
        self,
        *,
        last_event_id: str | None,
        role: HospitalRole,
        scoped_department: str | None,
    ) -> list[dict[str, Any]]:
        """Return buffered authorized events after `last_event_id` (if still in memory)."""
        if not last_event_id:
            return []
        with self._lock:
            items = list(self._recent)
        found = False
        out: list[dict[str, Any]] = []
        for ev in items:
            if not found:
                if ev.get("event_id") == last_event_id:
                    found = True
                continue
            if is_user_authorized_for_event(
                role=role,
                scoped_department=scoped_department,
                event_department=ev.get("department"),
                secondary_department=ev.get("secondary_department"),
            ):
                out.append(ev)
        return out


event_hub = RealTimeEventHub()
