"""Authenticated SSE real-time stream, authoritative snapshot & admin outbox stats (MED-09, MED-12)."""

import asyncio
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import SessionLocal, get_db
from app.models.enums import HospitalRole
from app.models.user import User
from app.services.beds import list_beds
from app.services.dashboard import get_dashboard_summary
from app.services.events import event_hub, format_sse_message
from app.services.outbox import (
    get_latest_event_id,
    get_outbox_stats,
    list_replay_events_from_db,
)
from app.services.patient import get_scoped_department, list_encounters
from app.services.resource_bundles import list_resource_bundles
from app.services.transfers import list_transfer_records

router = APIRouter(prefix="/events", tags=["Real-Time Events"])

HEARTBEAT_SECONDS = 15.0


@router.get(
    "/stream",
    summary="Authenticated Server-Sent Events stream with RBAC, department scoping & replay",
)
async def stream_events(
    request: Request,
    last_event_id_query: str | None = Query(default=None, alias="last_event_id"),
    last_event_id_header: str | None = Header(default=None, alias="Last-Event-ID"),
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
) -> StreamingResponse:
    role = current_user.role
    scoped_dept = get_scoped_department(current_user)
    replay_cursor = last_event_id_header or last_event_id_query
    loop = asyncio.get_running_loop()
    sub_id, queue = event_hub.subscribe(
        role=role,
        scoped_department=scoped_dept,
        loop=loop,
    )

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            # 1. Handshake frame
            yield format_sse_message(
                "connected",
                {
                    "status": "connected",
                    "role": role.value,
                    "department_scope": scoped_dept or "all",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )

            # 2. Replay missed authorized events (preferring durable DB rows across restarts)
            if replay_cursor:
                with SessionLocal() as replay_db:
                    missed = list_replay_events_from_db(
                        replay_db,
                        last_event_id=replay_cursor,
                        role=role,
                        scoped_department=scoped_dept,
                    )
                if not missed:
                    missed = event_hub.get_recent_since(
                        last_event_id=replay_cursor,
                        role=role,
                        scoped_department=scoped_dept,
                    )
                for ev in missed:
                    yield format_sse_message(
                        ev.get("event_type", "update"),
                        ev,
                        event_id=ev.get("event_id"),
                    )

            # 3. Live stream loop with 1s disconnect detection and 15s keepalive heartbeats
            idle_seconds = 0
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=1.0)
                    idle_seconds = 0
                    yield format_sse_message(
                        ev.get("event_type", "update"),
                        ev,
                        event_id=ev.get("event_id"),
                    )
                except TimeoutError:
                    idle_seconds += 1
                    if idle_seconds >= int(HEARTBEAT_SECONDS):
                        idle_seconds = 0
                        yield ": keepalive\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            event_hub.unsubscribe(sub_id)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/snapshot",
    summary="Authoritative database snapshot for reconnection recovery (RBAC & dept-scoped)",
)
def get_authoritative_snapshot(
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    scoped_dept = get_scoped_department(current_user)
    encounters = list_encounters(
        db, active_only=False, department=scoped_dept, actor=current_user
    )
    bundles = list_resource_bundles(db, current_user)
    beds = list_beds(db, department=scoped_dept)
    transfers = list_transfer_records(db, current_user, limit=50)
    summary = get_dashboard_summary(db)
    latest_event_id = get_latest_event_id(
        db, role=current_user.role, scoped_department=scoped_dept
    )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "latest_event_id": latest_event_id,
        "department_scope": scoped_dept or "all",
        "kpis": summary.kpis.model_dump(mode="json"),
        "patient_queue": [e.model_dump(mode="json") for e in encounters],
        "resource_bundles": [b.model_dump(mode="json") for b in bundles],
        "beds": [b.model_dump(mode="json") for b in beds],
        "transfers": [t.model_dump(mode="json") for t in transfers],
    }


@router.get(
    "/outbox/stats",
    summary="Outbox delivery statistics (Hospital Administrator only)",
)
def outbox_stats(
    _current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return get_outbox_stats(db)
