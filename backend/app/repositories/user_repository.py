"""User persistence repository."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.records import UserRecord, UserRole
from app.models.user import UserModel
from app.repositories.errors import DuplicateEmailError


def _to_record(model: UserModel) -> UserRecord:
    return UserRecord(
        id=model.id,
        name=model.name,
        email=model.email,
        password_hash=model.password_hash,
        role=UserRole(model.role),
        created_at=model.created_at,
    )


class UserRepository:
    """SQLAlchemy-backed repository for user accounts."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        name: str,
        email: str,
        password_hash: str,
        role: UserRole = UserRole.USER,
    ) -> UserRecord:
        model = UserModel(
            name=name.strip(),
            email=email.strip().lower(),
            password_hash=password_hash,
            role=role,
        )
        self._session.add(model)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateEmailError("An account with this email already exists.") from exc
        return _to_record(model)

    def get_by_id(self, user_id: int) -> UserRecord | None:
        stmt = select(UserModel).where(UserModel.id == user_id)
        model = self._session.scalars(stmt).first()
        return _to_record(model) if model is not None else None

    def get_by_email(self, email: str) -> UserRecord | None:
        normalized = email.strip().lower()
        stmt = select(UserModel).where(UserModel.email == normalized)
        model = self._session.scalars(stmt).first()
        return _to_record(model) if model is not None else None
