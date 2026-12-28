"""Controlled test-only fault-injection hooks (strictly disabled in production).

Supports deterministic simulation of:
- `db_transaction_failure`
- `destination_allocation_failure`
- `outbox_delivery_failure`
- `worker_crash`
- `client_disconnect`
- `event_replay_recovery`

Safety rule:
- Cannot be enabled when `APP_ENV` is `production` or `prod` — attempting to do so
  raises `RuntimeError`.
- Disabled by default; requires explicit programmatic registration inside tests.
"""

from collections.abc import Iterator
from contextlib import contextmanager
import os
import threading
from typing import Literal

from app.core.config import get_settings

FaultName = Literal[
    "db_transaction_failure",
    "destination_allocation_failure",
    "outbox_delivery_failure",
    "worker_crash",
    "client_disconnect",
    "event_replay_recovery",
]


class InjectedFaultError(RuntimeError):
    """Raised deterministically when a test-only fault hook triggers."""


class _FaultRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._remaining: dict[str, int] = {}

    def _assert_not_production(self) -> None:
        env = get_settings().app_env.strip().lower()
        if env in ("production", "prod"):
            raise RuntimeError("Fault injection is strictly prohibited in production.")

    def is_enabled(self) -> bool:
        env = get_settings().app_env.strip().lower()
        if env in ("production", "prod"):
            return False
        if os.environ.get("ENABLE_FAULT_INJECTION", "").strip().lower() in ("1", "true", "yes"):
            return True
        with self._lock:
            return bool(self._remaining)

    def arm(self, fault: FaultName, times: int = 1) -> None:
        self._assert_not_production()
        with self._lock:
            self._remaining[fault] = max(1, times)

    def clear(self, fault: FaultName | None = None) -> None:
        with self._lock:
            if fault is None:
                self._remaining.clear()
            else:
                self._remaining.pop(fault, None)

    def maybe_trigger(self, fault: FaultName, message: str | None = None) -> None:
        env = get_settings().app_env.strip().lower()
        if env in ("production", "prod"):
            return
        should_raise = False
        with self._lock:
            left = self._remaining.get(fault, 0)
            if left > 0:
                if left == 1:
                    self._remaining.pop(fault, None)
                else:
                    self._remaining[fault] = left - 1
                should_raise = True
        if should_raise:
            raise InjectedFaultError(message or f"Simulated fault triggered: {fault}")


fault_injector = _FaultRegistry()


@contextmanager
def inject_fault(fault: FaultName, *, times: int = 1) -> Iterator[None]:
    """Context manager to arm a test-only fault hook and always clean it up."""
    fault_injector.arm(fault, times=times)
    try:
        yield
    finally:
        fault_injector.clear(fault)
