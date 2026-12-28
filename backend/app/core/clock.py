"""Injectable UTC clock abstraction for deterministic hold expiry testing (MED-05)."""

from datetime import datetime, timedelta, timezone
from typing import Protocol


class Clock(Protocol):
    """Minimal UTC clock interface."""

    def now(self) -> datetime: ...


class SystemClock:
    """Default production clock backed by UTC wall-clock time."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FrozenClock:
    """Mutable deterministic clock for automated expiry tests."""

    def __init__(self, initial: datetime | None = None) -> None:
        base = initial or datetime.now(timezone.utc)
        self._current = base if base.tzinfo else base.replace(tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._current

    def advance(
        self,
        *,
        seconds: float = 0,
        minutes: float = 0,
        hours: float = 0,
    ) -> datetime:
        self._current = self._current + timedelta(
            seconds=seconds, minutes=minutes, hours=hours
        )
        return self._current

    def set(self, target: datetime) -> datetime:
        self._current = target if target.tzinfo else target.replace(tzinfo=timezone.utc)
        return self._current


_active_clock: Clock = SystemClock()


def get_clock() -> Clock:
    """Return the currently configured application clock."""
    return _active_clock


def set_clock(clock: Clock) -> None:
    """Override the application clock (intended for automated tests)."""
    global _active_clock
    _active_clock = clock


def reset_clock() -> None:
    """Restore the default SystemClock."""
    global _active_clock
    _active_clock = SystemClock()
