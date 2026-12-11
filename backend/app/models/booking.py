"""Booking ORM model (document 2, section 2.4)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.mysql import BIGINT, INTEGER
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.bookings import BookingStatus
from app.models.base import Base, UTCDateTime, enum_values, utc_now

if TYPE_CHECKING:
    from app.models.event import EventModel
    from app.models.user import UserModel


class BookingModel(Base):
    """Persisted ticket booking record."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("tickets >= 1", name="ck_bookings_tickets_at_least_one"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_bookings_user_idempotency"),
        Index("ix_bookings_user_booked_at", "user_id", "booked_at"),
        Index("ix_bookings_event_status", "event_id", "status"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    # RESTRICT preserves BR-11 at the DB layer so events/users with bookings cannot be deleted.
    user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    event_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("events.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tickets: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    total_cents: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    status: Mapped[BookingStatus] = mapped_column(
        SAEnum(
            BookingStatus,
            values_callable=enum_values,
            name="booking_status",
        ),
        nullable=False,
        default=BookingStatus.CONFIRMED,
    )
    booked_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    booking_reference: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)

    user: Mapped[UserModel] = relationship(back_populates="bookings")
    event: Mapped[EventModel] = relationship(back_populates="bookings")
