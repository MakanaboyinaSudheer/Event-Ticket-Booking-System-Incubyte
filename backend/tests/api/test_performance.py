"""Performance benchmark for upcoming event listing (NFR-09, TC-N05)."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.config import Settings
from app.domain.records import EventCategory
from app.infrastructure.database import create_session_factory
from app.main import create_app
from app.models.event import EventModel
from tests.support.fixed_clock import FixedClock


def test_list_events_p95_under_300ms_with_1000_events(
    api_settings: Settings,
    api_engine: Engine,
) -> None:
    """TC-N05: GET /api/events returns first page with p95 < 300ms over 1,000 events."""
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)
    session_factory = create_session_factory(api_engine)
    categories = list(EventCategory)

    with session_factory() as session:
        session.bulk_save_objects(
            [
                EventModel(
                    event_code=f"PERF-{i:04d}",
                    name=f"Performance Event {i}",
                    venue=f"Venue {i % 20}",
                    category=categories[i % len(categories)],
                    starts_at=now + timedelta(hours=1 + i),
                    price_cents=2000 + (i % 50) * 100,
                    total_seats=100,
                    seats_available=100,
                    created_at=now,
                    updated_at=now,
                )
                for i in range(1000)
            ]
        )
        session.commit()

    app = create_app(settings=api_settings, session_factory=session_factory, clock=clock)
    try:
        with TestClient(app) as client:
            warm = client.get("/api/events?page=1&limit=20")
            assert warm.status_code == 200
            assert warm.json()["total"] == 1000

            durations_ms: list[float] = []
            for _ in range(25):
                start = time.perf_counter()
                resp = client.get("/api/events?page=1&limit=20")
                elapsed = (time.perf_counter() - start) * 1000.0
                assert resp.status_code == 200
                durations_ms.append(elapsed)

            durations_ms.sort()
            p95 = durations_ms[int(0.95 * len(durations_ms)) - 1]
            assert p95 < 300.0, f"Expected p95 < 300ms, got {p95:.2f}ms"
    finally:
        with api_engine.begin() as conn:
            conn.execute(text("DELETE FROM events"))
