"""Idempotent seed script integration tests (document 4 section 4.4; document 5 section 5.6)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.records import EventCategory, UserRole
from app.models.event import EventModel
from app.models.user import UserModel
from app.seed import seed_database


def test_seed_database_is_idempotent_and_creates_expected_entities(db_session: Session) -> None:
    seed_database(
        db_session,
        admin_email="admin@example.com",
        admin_password="AdminPassword123!",
    )

    first_users = int(db_session.scalar(select(func.count()).select_from(UserModel)) or 0)
    first_events = int(db_session.scalar(select(func.count()).select_from(EventModel)) or 0)
    assert first_users >= 2
    assert first_events >= 12

    admin = db_session.scalars(
        select(UserModel).where(UserModel.email == "admin@example.com")
    ).first()
    assert admin is not None
    assert admin.role is UserRole.ADMIN

    categories = set(db_session.scalars(select(EventModel.category)).all())
    assert categories == set(EventCategory)

    # Running a second time creates nothing new
    seed_database(
        db_session,
        admin_email="admin@example.com",
        admin_password="AdminPassword123!",
    )
    second_users = int(db_session.scalar(select(func.count()).select_from(UserModel)) or 0)
    second_events = int(db_session.scalar(select(func.count()).select_from(EventModel)) or 0)
    assert second_users == first_users
    assert second_events == first_events
