"""Declarative base and shared column types for SQLAlchemy ORM models."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any

from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import DateTime, TypeDecorator, TypeEngine


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp for ORM column defaults."""
    return datetime.now(UTC)


def enum_values(enum_cls: type[Enum]) -> list[str]:
    """Persist enum string values rather than member names in MySQL ENUM columns."""
    return [str(member.value) for member in enum_cls]


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


class UTCDateTime(TypeDecorator[datetime]):
    """Store timezone-aware UTC datetimes in MySQL DATETIME(6) and restore UTC tzinfo on read."""

    impl = DateTime(timezone=False)
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Any]:
        if dialect.name == "mysql":
            return dialect.type_descriptor(mysql.DATETIME(fsp=6))
        return dialect.type_descriptor(DateTime(timezone=False))

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("UTCDateTime requires a timezone-aware datetime.")
        # MySQL DATETIME(6) stores timestamps without timezone offsets; convert to naive UTC.
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
