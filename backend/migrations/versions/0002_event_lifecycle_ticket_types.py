"""Add event lifecycle states and typed ticket inventory.

Revision ID: 0002_event_lifecycle_ticket_types
Revises: 0001_initial_schema
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0002_ticket_types"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    event_columns = {column["name"] for column in inspector.get_columns("events")}
    if "status" not in event_columns:
        op.add_column(
            "events",
            sa.Column(
                "status",
                sa.Enum(
                    "draft",
                    "published",
                    "booking_open",
                    "booking_closed",
                    "cancelled",
                    "completed",
                    "archived",
                    name="event_status",
                ),
                nullable=False,
                server_default="published",
            ),
        )
    event_indexes = {index["name"] for index in inspector.get_indexes("events")}
    if "ix_events_status_starts_at" not in event_indexes:
        op.create_index(
            "ix_events_status_starts_at", "events", ["status", "starts_at"], unique=False
        )

    table_names = set(inspector.get_table_names())
    if "ticket_types" not in table_names:
        op.create_table(
            "ticket_types",
            sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
            sa.Column("event_id", mysql.BIGINT(unsigned=True), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("description", sa.String(length=1000), nullable=True),
            sa.Column("price_cents", mysql.INTEGER(unsigned=True), nullable=False),
            sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
            sa.Column("total_capacity", mysql.INTEGER(unsigned=True), nullable=False),
            sa.Column("available_quantity", mysql.INTEGER(unsigned=True), nullable=False),
            sa.Column("sales_starts_at", mysql.DATETIME(fsp=6), nullable=True),
            sa.Column("sales_ends_at", mysql.DATETIME(fsp=6), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
            sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
            sa.CheckConstraint("price_cents > 0", name="ck_ticket_types_price_positive"),
            sa.CheckConstraint(
                "available_quantity <= total_capacity",
                name="ck_ticket_types_available_capacity",
            ),
            sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("event_id", "name", name="uq_ticket_types_event_name"),
            mysql_charset="utf8mb4",
            mysql_collate="utf8mb4_0900_ai_ci",
            mysql_engine="InnoDB",
        )
    table_names = set(sa.inspect(bind).get_table_names())
    ticket_indexes = (
        {index["name"] for index in sa.inspect(bind).get_indexes("ticket_types")}
        if "ticket_types" in table_names
        else set()
    )
    if "ix_ticket_types_event_active" not in ticket_indexes:
        op.create_index(
            "ix_ticket_types_event_active",
            "ticket_types",
            ["event_id", "is_active"],
            unique=False,
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    table_names = set(inspector.get_table_names())
    if "ticket_types" in table_names:
        ticket_indexes = {index["name"] for index in inspector.get_indexes("ticket_types")}
        if "ix_ticket_types_event_active" in ticket_indexes:
            op.drop_index("ix_ticket_types_event_active", table_name="ticket_types")
        op.drop_table("ticket_types")
    event_indexes = {index["name"] for index in inspector.get_indexes("events")}
    if "ix_events_status_starts_at" in event_indexes:
        op.drop_index("ix_events_status_starts_at", table_name="events")
    event_columns = {column["name"] for column in inspector.get_columns("events")}
    if "status" in event_columns:
        op.drop_column("events", "status")
