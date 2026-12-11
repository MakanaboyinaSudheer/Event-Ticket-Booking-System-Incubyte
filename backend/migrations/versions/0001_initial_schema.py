"""Initial schema: users, events, bookings.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-11
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            sa.Enum("user", "admin", name="user_role"),
            nullable=False,
            server_default="user",
        ),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_ai_ci",
        mysql_engine="InnoDB",
    )

    op.create_table(
        "events",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("event_code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("venue", sa.String(length=200), nullable=False),
        sa.Column(
            "category",
            sa.Enum("concert", "conference", "sports", "theatre", name="event_category"),
            nullable=False,
        ),
        sa.Column("starts_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("price_cents", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("total_seats", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("seats_available", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.CheckConstraint("price_cents > 0", name="ck_events_price_positive"),
        sa.CheckConstraint("total_seats >= 0", name="ck_events_total_seats_non_negative"),
        sa.CheckConstraint("seats_available <= total_seats", name="ck_events_seats_within_total"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_code", name="uq_events_event_code"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_ai_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_events_starts_at", "events", ["starts_at"], unique=False)
    op.create_index(
        "ix_events_category_starts_at",
        "events",
        ["category", "starts_at"],
        unique=False,
    )

    op.create_table(
        "bookings",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("event_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("tickets", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("unit_price_cents", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column("total_cents", mysql.INTEGER(unsigned=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum("confirmed", "cancelled", name="booking_status"),
            nullable=False,
            server_default="confirmed",
        ),
        sa.Column("booked_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.Column("cancelled_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.CheckConstraint("tickets >= 1", name="ck_bookings_tickets_at_least_one"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_bookings_user_idempotency"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_ai_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_bookings_user_booked_at", "bookings", ["user_id", "booked_at"], unique=False
    )
    op.create_index("ix_bookings_event_status", "bookings", ["event_id", "status"], unique=False)


def downgrade() -> None:
    op.drop_table("bookings")
    op.drop_table("events")
    op.drop_table("users")
