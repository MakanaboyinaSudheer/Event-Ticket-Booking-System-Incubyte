"""Add reservation, payment, booking item, QR ticket, check-in and outbox workflows.

Revision ID: 0003_ticketing
Revises: 0002_ticket_types
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0003_ticketing"
down_revision: str | None = "0002_ticket_types"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.alter_column(
        "bookings",
        "status",
        existing_type=sa.Enum(
            "confirmed",
            "cancelled",
            name="booking_status",
        ),
        type_=sa.Enum(
            "pending",
            "payment_pending",
            "confirmed",
            "failed",
            "expired",
            "cancel_request",
            "cancelled",
            "refund_pending",
            "refunded",
            name="booking_status",
        ),
        existing_nullable=False,
        existing_server_default="confirmed",
    )
    op.add_column("bookings", sa.Column("booking_reference", sa.String(length=32), nullable=True))
    op.create_index("ix_bookings_reference", "bookings", ["booking_reference"], unique=True)
    op.add_column("bookings", sa.Column("expires_at", mysql.DATETIME(fsp=6), nullable=True))

    op.create_table(
        "booking_items",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("booking_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("ticket_type_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("ticket_type_name", sa.String(length=120), nullable=False),
        sa.Column("quantity", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("unit_price_cents", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("total_cents", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.CheckConstraint("quantity >= 1", name="ck_booking_items_quantity"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ticket_type_id"], ["ticket_types.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )

    op.create_table(
        "reservation_holds",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("event_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("ticket_type_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("quantity", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum("held", "confirmed", "expired", "released", name="hold_status"),
            nullable=False,
        ),
        sa.Column("expires_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.CheckConstraint("quantity >= 1", name="ck_reservation_holds_quantity"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["ticket_type_id"], ["ticket_types.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_reservation_holds_public_id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_reservation_holds_expiry", "reservation_holds", ["status", "expires_at"], unique=False
    )

    op.create_table(
        "payments",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("booking_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_order_id", sa.String(length=128), nullable=True),
        sa.Column("provider_payment_id", sa.String(length=128), nullable=True),
        sa.Column("amount_cents", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "created",
                "pending",
                "succeeded",
                "failed",
                "cancelled",
                "refund_pending",
                "partially_refunded",
                "refunded",
                name="payment_status",
            ),
            nullable=False,
        ),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "provider_order_id", name="uq_payments_provider_order"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_payments_booking_status", "payments", ["booking_id", "status"], unique=False
    )

    op.create_table(
        "issued_tickets",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=64), nullable=False),
        sa.Column("qr_token_hash", sa.String(length=64), nullable=False),
        sa.Column("booking_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("event_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("ticket_type_name", sa.String(length=120), nullable=False),
        sa.Column(
            "status",
            sa.Enum("valid", "cancelled", "refunded", "invalidated", name="issued_ticket_status"),
            nullable=False,
        ),
        sa.Column("issued_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("checked_in_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_issued_tickets_public_id"),
        sa.UniqueConstraint("booking_id", "public_id", name="uq_issued_tickets_booking_public"),
        sa.UniqueConstraint("qr_token_hash", name="uq_issued_tickets_qr_hash"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_issued_tickets_event_status", "issued_tickets", ["event_id", "status"], unique=False
    )

    op.create_table(
        "ticket_check_ins",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("ticket_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("event_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("staff_user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("checked_in_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(["ticket_id"], ["issued_tickets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["staff_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticket_id", name="uq_ticket_check_ins_ticket"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )

    op.create_table(
        "refunds",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("payment_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("amount_cents", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("provider_refund_id", sa.String(length=128), nullable=True),
        sa.Column(
            "status",
            sa.Enum("pending", "succeeded", "failed", name="refund_status"),
            nullable=False,
        ),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )

    op.create_table(
        "notification_outbox",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("dedupe_key", sa.String(length=128), nullable=False),
        sa.Column("recipient", sa.String(length=254), nullable=False),
        sa.Column("template", sa.String(length=64), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("pending", "sending", "sent", "failed", name="notification_status"),
            nullable=False,
        ),
        sa.Column(
            "attempt_count", mysql.INTEGER(unsigned=True), nullable=False, server_default="0"
        ),
        sa.Column("last_error", sa.String(length=1000), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("sent_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dedupe_key", name="uq_notification_outbox_dedupe"),
        mysql_charset="utf8mb4",
        mysql_engine="InnoDB",
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    table_names = set(inspector.get_table_names())

    for table_name in (
        "notification_outbox",
        "refunds",
        "ticket_check_ins",
        "issued_tickets",
        "payments",
        "reservation_holds",
        "booking_items",
    ):
        if table_name not in table_names:
            continue
        op.drop_table(table_name)

    booking_indexes = {index["name"] for index in inspector.get_indexes("bookings")}
    if "ix_bookings_reference" in booking_indexes:
        op.drop_index("ix_bookings_reference", table_name="bookings")
    booking_columns = {column["name"] for column in inspector.get_columns("bookings")}
    if "expires_at" in booking_columns:
        op.drop_column("bookings", "expires_at")
    if "booking_reference" in booking_columns:
        op.drop_column("bookings", "booking_reference")

    op.alter_column(
        "bookings",
        "status",
        existing_type=sa.Enum(
            "pending",
            "payment_pending",
            "confirmed",
            "failed",
            "expired",
            "cancel_request",
            "cancelled",
            "refund_pending",
            "refunded",
            name="booking_status",
        ),
        type_=sa.Enum("confirmed", "cancelled", name="booking_status"),
        existing_nullable=False,
        existing_server_default="confirmed",
    )
