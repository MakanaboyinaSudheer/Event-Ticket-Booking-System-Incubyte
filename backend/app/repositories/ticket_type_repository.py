"""Persistence operations for event ticket types."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.records import TicketTypeRecord
from app.models.ticket_type import TicketTypeModel


def ticket_type_to_record(model: TicketTypeModel) -> TicketTypeRecord:
    return TicketTypeRecord(
        id=model.id,
        event_id=model.event_id,
        name=model.name,
        description=model.description,
        price_cents=model.price_cents,
        currency=model.currency,
        total_capacity=model.total_capacity,
        available_quantity=model.available_quantity,
        sales_starts_at=model.sales_starts_at,
        sales_ends_at=model.sales_ends_at,
        is_active=model.is_active,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class TicketTypeRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_event(self, event_id: int) -> list[TicketTypeRecord]:
        rows = self._session.scalars(
            select(TicketTypeModel)
            .where(TicketTypeModel.event_id == event_id)
            .order_by(TicketTypeModel.id.asc())
        ).all()
        return [ticket_type_to_record(row) for row in rows]

    def create(
        self,
        *,
        event_id: int,
        name: str,
        description: str | None,
        price_cents: int,
        currency: str,
        total_capacity: int,
        sales_starts_at: datetime | None,
        sales_ends_at: datetime | None,
        is_active: bool,
    ) -> TicketTypeRecord:
        model = TicketTypeModel(
            event_id=event_id,
            name=name,
            description=description,
            price_cents=price_cents,
            currency=currency,
            total_capacity=total_capacity,
            available_quantity=total_capacity,
            sales_starts_at=sales_starts_at,
            sales_ends_at=sales_ends_at,
            is_active=is_active,
        )
        self._session.add(model)
        self._session.flush()
        return ticket_type_to_record(model)
