"""Async lifecycle wrapper around the transactional outbox delivery worker (MED-12)."""

import asyncio
import logging
import os
import socket
import threading
import uuid

from app.db.session import SessionLocal
from app.services.outbox import claim_and_deliver_batch

logger = logging.getLogger(__name__)


class OutboxWorker:
    """Polls `outbox_events` and publishes committed events to the real-time hub.

    Uses a `threading.Event` and loop-safe task tracking so multiple event loops
    (e.g. during reload or multi-client integration tests) never raise cross-loop
    `RuntimeError`s.
    """

    def __init__(self, poll_interval_seconds: float = 1.0, batch_size: int = 25) -> None:
        self.poll_interval_seconds = poll_interval_seconds
        self.batch_size = batch_size
        self.worker_id = f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self._stop_flag = threading.Event()
        self._lock = threading.Lock()
        self._refcount = 0
        self._task: asyncio.Task[None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def run_once(self) -> dict[str, int]:
        """Run one synchronous poll/claim/deliver cycle using a fresh DB session."""
        with SessionLocal() as db:
            return claim_and_deliver_batch(
                db,
                worker_id=self.worker_id,
                batch_size=self.batch_size,
            )

    async def _loop_coro(self) -> None:
        logger.info(
            "OutboxWorker %s started (interval=%.1fs).",
            self.worker_id,
            self.poll_interval_seconds,
        )
        while not self._stop_flag.is_set():
            try:
                stats = await asyncio.to_thread(self.run_once)
                if stats["claimed"] > 0:
                    logger.debug("OutboxWorker %s cycle: %s", self.worker_id, stats)
            except Exception as exc:
                logger.warning(
                    "OutboxWorker %s poll error (%s).",
                    self.worker_id,
                    type(exc).__name__,
                )
            await asyncio.sleep(self.poll_interval_seconds)
        logger.info("OutboxWorker %s stopped cleanly.", self.worker_id)

    def start(self) -> None:
        loop = asyncio.get_running_loop()
        with self._lock:
            self._refcount += 1
            if self._task is not None and not self._task.done():
                return
            self._stop_flag.clear()
            self._loop = loop
            self._task = loop.create_task(
                self._loop_coro(), name=f"outbox-worker-{self.worker_id}"
            )

    async def stop(self) -> None:
        current_loop = asyncio.get_running_loop()
        with self._lock:
            self._refcount = max(0, self._refcount - 1)
            if self._refcount > 0:
                return
            self._stop_flag.set()
            task = self._task
            task_loop = self._loop
            self._task = None
            self._loop = None

        if task is None:
            return
        if task_loop is current_loop:
            task.cancel()
            try:
                await asyncio.wait_for(task, timeout=3.0)
            except (TimeoutError, asyncio.CancelledError):
                pass
        elif not task.done():
            try:
                task_loop.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass


outbox_worker = OutboxWorker()
