"""Event ORM model (document 2, section 2.4)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Index, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.mysql import BIGINT, INTEGER
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.records import EventCategory as EventCategory
from app.domain.records import EventStatus as EventStatus
from app.models.base import Base, UTCDateTime, enum_values, utc_now

if TYPE_CHECKING:
    from app.models.booking import BookingModel


class EventModel(Base):
    """Ticketed event."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("price_cents > 0", name="ck_events_price_positive"),
        CheckConstraint("total_seats >= 0", name="ck_events_total_seats_non_negative"),
        CheckConstraint("seats_available <= total_seats", name="ck_events_seats_within_total"),
        Index("ix_events_starts_at", "starts_at"),
        Index("ix_events_category_starts_at", "category", "starts_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    event_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    venue: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[EventCategory] = mapped_column(
        SAEnum(
            EventCategory,
            values_callable=enum_values,
            name="event_category",
        ),
        nullable=False,
    )
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    price_cents: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    total_seats: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    seats_available: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    status: Mapped[EventStatus] = mapped_column(
        SAEnum(
            EventStatus,
            values_callable=enum_values,
            name="event_status",
        ),
        nullable=False,
        default=EventStatus.PUBLISHED,
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    bookings: Mapped[list[BookingModel]] = relationship(
        back_populates="event",
        passive_deletes=True,
    )
