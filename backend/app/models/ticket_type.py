"""Ticket category and inventory persistence model."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String
from sqlalchemy.dialects.mysql import BIGINT, INTEGER
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UTCDateTime, utc_now

if TYPE_CHECKING:
    from app.models.event import EventModel


class TicketTypeModel(Base):
    __tablename__ = "ticket_types"
    __table_args__ = (
        CheckConstraint("price_cents > 0", name="ck_ticket_types_price_positive"),
        CheckConstraint(
            "available_quantity <= total_capacity",
            name="ck_ticket_types_available_capacity",
        ),
        Index("ix_ticket_types_event_active", "event_id", "is_active"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    price_cents: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    total_capacity: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    available_quantity: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    sales_starts_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    sales_ends_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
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

    event: Mapped[EventModel] = relationship()
