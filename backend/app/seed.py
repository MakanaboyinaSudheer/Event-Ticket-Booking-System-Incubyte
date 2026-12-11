"""Idempotent database seed script for demos and initial admin setup.

Run with: ``python -m app.seed`` (document 3, section 3.2; document 5, section 5.6).
"""

from __future__ import annotations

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

_SAMPLE_EVENTS: tuple[dict[str, object], ...] = (
    {
        "event_code": "CON-2026-01",
        "name": "Midnight Jazz Sessions",
        "venue": "Blue Note Symphony Hall",
        "category": EventCategory.CONCERT,
        "days_ahead": 5,
        "price_cents": 4500,
        "total_seats": 120,
        "seats_available": 14,
    },
    {
        "event_code": "CON-2026-02",
        "name": "Indie Echoes Live",
        "venue": "Skyline Open Arena",
        "category": EventCategory.CONCERT,
        "days_ahead": 12,
        "price_cents": 6500,
        "total_seats": 300,
        "seats_available": 180,
    },
    {
        "event_code": "CON-2026-03",
        "name": "Acoustic Sunset Showcase",
        "venue": "Harbor Pavilion",
        "category": EventCategory.CONCERT,
        "days_ahead": 21,
        "price_cents": 3500,
        "total_seats": 80,
        "seats_available": 0,
    },
    {
        "event_code": "CONF-2026-01",
        "name": "Distributed Systems Summit",
        "venue": "Metro Convention Center",
        "category": EventCategory.CONFERENCE,
        "days_ahead": 9,
        "price_cents": 19900,
        "total_seats": 400,
        "seats_available": 240,
    },
    {
        "event_code": "CONF-2026-02",
        "name": "Craft & TDD Forum",
        "venue": "TechHub Auditorium",
        "category": EventCategory.CONFERENCE,
        "days_ahead": 18,
        "price_cents": 12900,
        "total_seats": 150,
        "seats_available": 8,
    },
    {
        "event_code": "CONF-2026-03",
        "name": "AI Engineering Expo",
        "venue": "Grand Expo Hall B",
        "category": EventCategory.CONFERENCE,
        "days_ahead": 34,
        "price_cents": 14900,
        "total_seats": 500,
        "seats_available": 420,
    },
    {
        "event_code": "SPRT-2026-01",
        "name": "City United vs Rovers Derby",
        "venue": "National Stadium",
        "category": EventCategory.SPORTS,
        "days_ahead": 7,
        "price_cents": 5500,
        "total_seats": 1000,
        "seats_available": 95,
    },
    {
        "event_code": "SPRT-2026-02",
        "name": "Championship Basketball Finals",
        "venue": "Central Indoor Arena",
        "category": EventCategory.SPORTS,
        "days_ahead": 28,
        "price_cents": 8500,
        "total_seats": 250,
        "seats_available": 0,
    },
    {
        "event_code": "SPRT-2026-03",
        "name": "Grand Prix Track Qualifier",
        "venue": "Silverstone Circuit",
        "category": EventCategory.SPORTS,
        "days_ahead": 52,
        "price_cents": 11000,
        "total_seats": 600,
        "seats_available": 480,
    },
    {
        "event_code": "THTR-2026-01",
        "name": "Hamlet: Modern Staging",
        "venue": "Royal Lyric Theatre",
        "category": EventCategory.THEATRE,
        "days_ahead": 14,
        "price_cents": 7200,
        "total_seats": 180,
        "seats_available": 64,
    },
    {
        "event_code": "THTR-2026-02",
        "name": "The Glass Orchestra",
        "venue": "West End Playhouse",
        "category": EventCategory.THEATRE,
        "days_ahead": 41,
        "price_cents": 6800,
        "total_seats": 140,
        "seats_available": 110,
    },
    {
        "event_code": "THTR-2026-03",
        "name": "Winter Opera Gala",
        "venue": "Grand Opera House",
        "category": EventCategory.THEATRE,
        "days_ahead": 75,
        "price_cents": 13500,
        "total_seats": 220,
        "seats_available": 175,
    },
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

        now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        for spec in _SAMPLE_EVENTS:
            code = str(spec["event_code"])
            exists = session.scalars(
                select(EventModel).where(EventModel.event_code == code)
            ).first()
            if exists is not None:
                continue
            days_ahead = int(spec["days_ahead"])  # type: ignore[arg-type]
            session.add(
                EventModel(
                    event_code=code,
                    name=str(spec["name"]),
                    venue=str(spec["venue"]),
                    category=spec["category"],  # type: ignore[arg-type]
                    starts_at=now + timedelta(days=days_ahead, hours=18),
                    price_cents=int(spec["price_cents"]),  # type: ignore[arg-type]
                    total_seats=int(spec["total_seats"]),  # type: ignore[arg-type]
                    seats_available=int(spec["seats_available"]),  # type: ignore[arg-type]
                )
            )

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
