"""Persistence models for reservations, payments, issued tickets and notifications."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.mysql import BIGINT, INTEGER
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UTCDateTime, enum_values, utc_now


class HoldStatus(StrEnum):
    HELD = "held"
    CONFIRMED = "confirmed"
    EXPIRED = "expired"
    RELEASED = "released"


class PaymentStatus(StrEnum):
    CREATED = "created"
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REFUND_PENDING = "refund_pending"
    PARTIALLY_REFUNDED = "partially_refunded"
    REFUNDED = "refunded"


class IssuedTicketStatus(StrEnum):
    VALID = "valid"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"
    INVALIDATED = "invalidated"


class RefundStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"


class ReservationHoldModel(Base):
    __tablename__ = "reservation_holds"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_reservation_holds_quantity"),
        Index("ix_reservation_holds_expiry", "status", "expires_at"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False
    )
    event_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("events.id"), nullable=False
    )
    ticket_type_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("ticket_types.id"), nullable=True
    )
    quantity: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    status: Mapped[HoldStatus] = mapped_column(
        SAEnum(HoldStatus, values_callable=enum_values, name="hold_status"),
        nullable=False,
        default=HoldStatus.HELD,
    )
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class BookingItemModel(Base):
    __tablename__ = "booking_items"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_booking_items_quantity"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False
    )
    ticket_type_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("ticket_types.id", ondelete="SET NULL"), nullable=True
    )
    ticket_type_name: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    total_cents: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")


class PaymentModel(Base):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_booking_status", "booking_id", "status"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("bookings.id"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_order_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    amount_cents: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        SAEnum(PaymentStatus, values_callable=enum_values, name="payment_status"),
        nullable=False,
        default=PaymentStatus.CREATED,
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )


class IssuedTicketModel(Base):
    __tablename__ = "issued_tickets"
    __table_args__ = (
        Index("ix_issued_tickets_event_status", "event_id", "status"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    qr_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    booking_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("bookings.id"), nullable=False
    )
    event_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("events.id"), nullable=False
    )
    ticket_type_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[IssuedTicketStatus] = mapped_column(
        SAEnum(IssuedTicketStatus, values_callable=enum_values, name="issued_ticket_status"),
        nullable=False,
        default=IssuedTicketStatus.VALID,
    )
    issued_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    checked_in_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class TicketCheckInModel(Base):
    __tablename__ = "ticket_check_ins"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    ticket_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("issued_tickets.id"), nullable=False, unique=True
    )
    event_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("events.id"), nullable=False
    )
    staff_user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("users.id"), nullable=False
    )
    checked_in_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class RefundModel(Base):
    __tablename__ = "refunds"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("payments.id"), nullable=False
    )
    amount_cents: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False)
    provider_refund_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[RefundStatus] = mapped_column(
        SAEnum(RefundStatus, values_callable=enum_values, name="refund_status"),
        nullable=False,
        default=RefundStatus.PENDING,
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )


class NotificationOutboxModel(Base):
    __tablename__ = "notification_outbox"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    dedupe_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    recipient: Mapped[str] = mapped_column(String(254), nullable=False)
    template: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[dict[str, object]] = mapped_column(sa.JSON(), nullable=False)
    status: Mapped[NotificationStatus] = mapped_column(
        SAEnum(NotificationStatus, values_callable=enum_values, name="notification_status"),
        nullable=False,
        default=NotificationStatus.PENDING,
    )
    attempt_count: Mapped[int] = mapped_column(INTEGER(unsigned=True), nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
