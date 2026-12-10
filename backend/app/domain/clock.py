"""Clock abstraction (ADR-009).

Business logic asks the clock for the current time instead of calling the system
clock. Tests inject a fixed clock, so time-based rules are deterministic (NFR-06).
"""

from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    """Anything that can report the current time as a timezone-aware datetime."""

    def now(self) -> datetime: ...


class SystemClock:
    """Production clock backed by the operating system, always in UTC."""

    def now(self) -> datetime:
        return datetime.now(UTC)
