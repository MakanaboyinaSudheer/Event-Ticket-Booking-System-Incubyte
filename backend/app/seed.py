"""Idempotent database seed script for demos and initial admin setup.

Run with: ``python -m app.seed`` (document 3, section 3.2; document 5, section 5.6).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import ConfigurationError, load_settings
from app.domain.records import EventCategory, UserRole
from app.infrastructure.database import create_db_engine, create_session_factory
from app.models.event import EventModel
from app.models.user import UserModel
from app.security.passwords import hash_password

DEMO_USER_EMAIL = "demo@example.com"
DEMO_USER_PASSWORD = "DemoUser123!"


@dataclass(frozen=True, slots=True)
class _SampleEventSpec:
    event_code: str
    name: str
    venue: str
    category: EventCategory
    days_ahead: int
    price_cents: int
    total_seats: int
    seats_available: int


_SAMPLE_EVENTS: tuple[_SampleEventSpec, ...] = (
    _SampleEventSpec(
        "CON-2026-01",
        "Midnight Jazz Sessions",
        "Blue Note Symphony Hall",
        EventCategory.CONCERT,
        5,
        4500,
        120,
        14,
    ),
    _SampleEventSpec(
        "CON-2026-02",
        "Indie Echoes Live",
        "Skyline Open Arena",
        EventCategory.CONCERT,
        12,
        6500,
        300,
        180,
    ),
    _SampleEventSpec(
        "CON-2026-03",
        "Acoustic Sunset Showcase",
        "Harbor Pavilion",
        EventCategory.CONCERT,
        21,
        3500,
        80,
        0,
    ),
    _SampleEventSpec(
        "CONF-2026-01",
        "Distributed Systems Summit",
        "Metro Convention Center",
        EventCategory.CONFERENCE,
        9,
        19900,
        400,
        240,
    ),
    _SampleEventSpec(
        "CONF-2026-02",
        "Craft & TDD Forum",
        "TechHub Auditorium",
        EventCategory.CONFERENCE,
        18,
        12900,
        150,
        8,
    ),
    _SampleEventSpec(
        "CONF-2026-03",
        "AI Engineering Expo",
        "Grand Expo Hall B",
        EventCategory.CONFERENCE,
        34,
        14900,
        500,
        420,
    ),
    _SampleEventSpec(
        "SPRT-2026-01",
        "City United vs Rovers Derby",
        "National Stadium",
        EventCategory.SPORTS,
        7,
        5500,
        1000,
        95,
    ),
    _SampleEventSpec(
        "SPRT-2026-02",
        "Championship Basketball Finals",
        "Central Indoor Arena",
        EventCategory.SPORTS,
        28,
        8500,
        250,
        0,
    ),
    _SampleEventSpec(
        "SPRT-2026-03",
        "Grand Prix Track Qualifier",
        "Silverstone Circuit",
        EventCategory.SPORTS,
        52,
        11000,
        600,
        480,
    ),
    _SampleEventSpec(
        "THTR-2026-01",
        "Hamlet: Modern Staging",
        "Royal Lyric Theatre",
        EventCategory.THEATRE,
        14,
        7200,
        180,
        64,
    ),
    _SampleEventSpec(
        "THTR-2026-02",
        "The Glass Orchestra",
        "West End Playhouse",
        EventCategory.THEATRE,
        41,
        6800,
        140,
        110,
    ),
    _SampleEventSpec(
        "THTR-2026-03",
        "Winter Opera Gala",
        "Grand Opera House",
        EventCategory.THEATRE,
        75,
        13500,
        220,
        175,
    ),
)


def _ensure_user(
    session: Session,
    *,
    name: str,
    email: str,
    password: str,
    role: UserRole,
) -> None:
    normalized = email.strip().lower()
    existing = session.scalars(select(UserModel).where(UserModel.email == normalized)).first()
    if existing is not None:
        return
    session.add(
        UserModel(
            name=name,
            email=normalized,
            password_hash=hash_password(password),
            role=role,
        )
    )


def _validate_production_admin(admin_email: str | None, admin_password: str | None) -> None:
    if not admin_email or not admin_email.strip():
        raise ConfigurationError("SEED_ADMIN_EMAIL is required when seeding production.")
    if not admin_password or len(admin_password) < 12 or "change-me" in admin_password.lower():
        raise ConfigurationError(
            "SEED_ADMIN_PASSWORD must be at least 12 characters and non-placeholder in production."
        )


def _seed_sample_events(session: Session) -> None:
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    for spec in _SAMPLE_EVENTS:
        exists = session.scalars(
            select(EventModel).where(EventModel.event_code == spec.event_code)
        ).first()
        if exists is not None:
            continue
        session.add(
            EventModel(
                event_code=spec.event_code,
                name=spec.name,
                venue=spec.venue,
                category=spec.category,
                starts_at=now + timedelta(days=spec.days_ahead, hours=18),
                price_cents=spec.price_cents,
                total_seats=spec.total_seats,
                seats_available=spec.seats_available,
            )
        )


def seed_database(
    session: Session,
    *,
    app_env: str = "development",
    enable_demo_seed: bool | None = None,
    admin_email: str | None,
    admin_password: str | None,
) -> None:
    """Insert initial admin and (in non-production or explicit opt-in) demo data idempotently."""
    should_seed_demo = (app_env != "production") if enable_demo_seed is None else enable_demo_seed

    if app_env == "production":
        _validate_production_admin(admin_email, admin_password)

    if admin_email and admin_password:
        _ensure_user(
            session,
            name="Administrator",
            email=admin_email,
            password=admin_password,
            role=UserRole.ADMIN,
        )

    if should_seed_demo:
        _ensure_user(
            session,
            name="Demo Customer",
            email=DEMO_USER_EMAIL,
            password=DEMO_USER_PASSWORD,
            role=UserRole.USER,
        )
        _seed_sample_events(session)

    session.commit()


def main() -> None:
    """CLI entrypoint: ``python -m app.seed``."""
    settings = load_settings()
    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        with session_factory() as session:
            seed_database(
                session,
                app_env=settings.app_env,
                enable_demo_seed=settings.enable_demo_seed,
                admin_email=settings.seed_admin_email,
                admin_password=settings.seed_admin_password,
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
