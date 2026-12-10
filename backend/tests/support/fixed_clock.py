"""Deterministic clock for tests (ADR-009, NFR-06)."""

from datetime import datetime, timedelta


class FixedClock:
    """A clock that always returns the same instant, set explicitly by the test."""

    def __init__(self, instant: datetime) -> None:
        self._instant = instant

    def now(self) -> datetime:
        return self._instant

    def advance(self, seconds: int) -> None:
        """Move the clock forward, for tests that cross a time boundary."""
        self._instant = self._instant + timedelta(seconds=seconds)
