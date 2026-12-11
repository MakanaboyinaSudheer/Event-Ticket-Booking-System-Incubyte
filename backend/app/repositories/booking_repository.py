"""Booking persistence repository."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.bookings import BookingRecord, BookingStatus
from app.domain.records import EventRecord
from app.models.booking import BookingModel
from app.models.event import EventModel
from app.repositories.event_repository import event_to_record


def _to_record(model: BookingModel) -> BookingRecord:
    return BookingRecord(
        id=model.id,
        user_id=model.user_id,
        event_id=model.event_id,
        tickets=model.tickets,
        unit_price_cents=model.unit_price_cents,
        total_cents=model.total_cents,
        status=BookingStatus(model.status),
        booked_at=model.booked_at,
        cancelled_at=model.cancelled_at,
    )


class BookingRepository:
    """SQLAlchemy-backed repository for bookings."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        *,
        user_id: int,
        event_id: int,
        tickets: int,
        unit_price_cents: int,
        total_cents: int,
        booked_at: datetime,
        idempotency_key: str | None = None,
    ) -> BookingRecord:
        model = BookingModel(
            user_id=user_id,
            event_id=event_id,
            tickets=tickets,
            unit_price_cents=unit_price_cents,
            total_cents=total_cents,
            status=BookingStatus.CONFIRMED,
            booked_at=booked_at,
            cancelled_at=None,
            idempotency_key=idempotency_key,
        )
        self._session.add(model)
        self._session.flush()
        return _to_record(model)

    def get_by_id(self, booking_id: int) -> BookingRecord | None:
        stmt = (
            select(BookingModel)
            .where(BookingModel.id == booking_id)
            .execution_options(populate_existing=True)
        )
        model = self._session.scalars(stmt).first()
        return _to_record(model) if model is not None else None

    def get_by_id_for_update(self, booking_id: int) -> BookingRecord | None:
        stmt = (
            select(BookingModel)
            .where(BookingModel.id == booking_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        model = self._session.scalars(stmt).first()
        return _to_record(model) if model is not None else None

    def get_by_idempotency_key(self, *, user_id: int, idempotency_key: str) -> BookingRecord | None:
        stmt = select(BookingModel).where(
            BookingModel.user_id == user_id,
            BookingModel.idempotency_key == idempotency_key,
        )
        model = self._session.scalars(stmt).first()
        return _to_record(model) if model is not None else None

    def list_by_user(
        self, *, user_id: int, page: int = 1, limit: int = 20
    ) -> tuple[list[BookingRecord], int]:
        count_stmt = (
            select(func.count()).select_from(BookingModel).where(BookingModel.user_id == user_id)
        )
        total = int(self._session.scalar(count_stmt) or 0)

        offset = (page - 1) * limit
        rows_stmt = (
            select(BookingModel)
            .where(BookingModel.user_id == user_id)
            .order_by(BookingModel.booked_at.desc(), BookingModel.id.desc())
            .offset(offset)
            .limit(limit)
        )
        rows = list(self._session.scalars(rows_stmt).all())
        return ([_to_record(row) for row in rows], total)

    def list_by_user_with_events(
        self, *, user_id: int, page: int = 1, limit: int = 20
    ) -> tuple[list[tuple[BookingRecord, EventRecord]], int]:
        """List a user's bookings joined with their events in constant query count."""
        count_stmt = (
            select(func.count()).select_from(BookingModel).where(BookingModel.user_id == user_id)
        )
        total = int(self._session.scalar(count_stmt) or 0)

        offset = (page - 1) * limit
        rows_stmt = (
            select(BookingModel, EventModel)
            .join(EventModel, BookingModel.event_id == EventModel.id)
            .where(BookingModel.user_id == user_id)
            .order_by(BookingModel.booked_at.desc(), BookingModel.id.desc())
            .offset(offset)
            .limit(limit)
        )
        joined = self._session.execute(rows_stmt).all()
        return ([(_to_record(b_row), event_to_record(e_row)) for b_row, e_row in joined], total)

    def mark_cancelled(self, booking_id: int, *, cancelled_at: datetime) -> BookingRecord | None:
        model = self._session.get(BookingModel, booking_id)
        if model is None:
            return None
        model.status = BookingStatus.CANCELLED
        model.cancelled_at = cancelled_at
        self._session.flush()
        return _to_record(model)
