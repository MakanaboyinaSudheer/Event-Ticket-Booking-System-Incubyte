"""Authentication use cases: registration and login (FR-01, FR-02, NFR-02)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.clock import Clock
from app.domain.errors import InvalidCredentialsError, ValidationError
from app.domain.records import UserRecord, UserRole
from app.repositories.errors import DuplicateEmailError
from app.repositories.user_repository import UserRepository
from app.security.passwords import hash_password, verify_password
from app.security.tokens import create_access_token

# Used to consume constant bcrypt time even when an email does not exist (anti-enumeration).
_DUMMY_BCRYPT_HASH = "$2b$12$C6UzMDM.H6dfI/f/IKcEeO9C2J0vL2x6E7lX5h/dM1nR5q1lK8W4a"


@dataclass(frozen=True, slots=True)
class LoginResult:
    """Result of a successful login."""

    access_token: str
    user: UserRecord


class AuthService:
    """Coordinates user registration and credential verification."""

    def __init__(
        self,
        *,
        user_repo: UserRepository,
        session: Session,
        settings: Settings,
        clock: Clock,
    ) -> None:
        self._user_repo = user_repo
        self._session = session
        self._settings = settings
        self._clock = clock

    def register(self, *, name: str, email: str, password: str) -> UserRecord:
        """Register a new standard user account (never allows self-assigned admin role)."""
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValidationError("Name is required.", details={"field": "name"})

        normalized_email = email.strip().lower()
        if len(password) < 8:
            raise ValidationError(
                "Password must be at least 8 characters long.",
                details={"field": "password"},
            )

        password_hash = hash_password(password)
        try:
            user = self._user_repo.create(
                name=cleaned_name,
                email=normalized_email,
                password_hash=password_hash,
                role=UserRole.USER,
            )
            self._session.commit()
        except DuplicateEmailError as exc:
            self._session.rollback()
            raise ValidationError(
                "An account with this email already exists.",
                details={"field": "email"},
            ) from exc
        return user

    def login(self, *, email: str, password: str) -> LoginResult:
        """Verify credentials and issue a signed JWT access token."""
        normalized_email = email.strip().lower()
        user = self._user_repo.get_by_email(normalized_email)
        if user is None:
            # Perform dummy bcrypt check so timing matches an existing-user mismatch.
            verify_password(password, _DUMMY_BCRYPT_HASH)
            raise InvalidCredentialsError("Invalid email or password.")

        if not verify_password(password, user.password_hash):
            raise InvalidCredentialsError("Invalid email or password.")

        token = create_access_token(
            user_id=user.id,
            role=user.role,
            secret=self._settings.jwt_secret,
            ttl_minutes=self._settings.jwt_ttl_minutes,
            clock=self._clock,
        )
        return LoginResult(access_token=token, user=user)
