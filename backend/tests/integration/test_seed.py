"""Idempotent seed script integration tests (document 4 section 4.4; document 5 section 5.6)."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import ConfigurationError
from app.domain.records import EventCategory, UserRole
from app.models.event import EventModel
from app.models.user import UserModel
from app.security.passwords import verify_password
from app.seed import seed_database


def test_seed_database_is_idempotent_in_development_mode(db_session: Session) -> None:
    seed_database(
        db_session,
        app_env="development",
        enable_demo_seed=True,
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
    original_hash = admin.password_hash

    categories = set(db_session.scalars(select(EventModel.category)).all())
    assert categories == set(EventCategory)

    # Repeated seed creates nothing new and never resets existing admin password
    seed_database(
        db_session,
        app_env="development",
        enable_demo_seed=True,
        admin_email="admin@example.com",
        admin_password="DifferentAdminPassword999!",
    )
    second_users = int(db_session.scalar(select(func.count()).select_from(UserModel)) or 0)
    second_events = int(db_session.scalar(select(func.count()).select_from(EventModel)) or 0)
    assert second_users == first_users
    assert second_events == first_events

    db_session.expire_all()
    admin_after = db_session.scalars(
        select(UserModel).where(UserModel.email == "admin@example.com")
    ).first()
    assert admin_after is not None
    assert admin_after.password_hash == original_hash
    assert verify_password("AdminPassword123!", admin_after.password_hash)


def test_production_seed_skips_demo_data_and_validates_admin_credentials(
    db_session: Session,
) -> None:
    with pytest.raises(ConfigurationError):
        seed_database(
            db_session,
            app_env="production",
            enable_demo_seed=False,
            admin_email="admin@example.com",
            admin_password="weak",
        )

    with pytest.raises(ConfigurationError):
        seed_database(
            db_session,
            app_env="production",
            enable_demo_seed=False,
            admin_email="admin@example.com",
            admin_password="change-me-admin-1234",
        )

    seed_database(
        db_session,
        app_env="production",
        enable_demo_seed=False,
        admin_email="prod-admin@example.com",
        admin_password="VeryStrongProdPassword!2026",
    )

    users = list(db_session.scalars(select(UserModel)).all())
    events = list(db_session.scalars(select(EventModel)).all())
    assert len(users) == 1
    assert users[0].email == "prod-admin@example.com"
    assert users[0].role is UserRole.ADMIN
    assert events == []
