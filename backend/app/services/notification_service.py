"""Notification outbox persistence and mock/provider-independent delivery boundary."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.clock import Clock
from app.models.ticketing import NotificationOutboxModel, NotificationStatus


class NotificationService:
    def __init__(self, *, session: Session, clock: Clock) -> None:
        self._session = session
        self._clock = clock

    def enqueue(
        self,
        *,
        dedupe_key: str,
        recipient: str,
        template: str,
        payload: dict[str, Any],
    ) -> NotificationOutboxModel:
        existing = self._session.scalars(
            select(NotificationOutboxModel).where(NotificationOutboxModel.dedupe_key == dedupe_key)
        ).first()
        if existing is not None:
            return existing
        item = NotificationOutboxModel(
            dedupe_key=dedupe_key,
            recipient=recipient,
            template=template,
            payload_json=payload,
            status=NotificationStatus.PENDING,
            attempt_count=0,
            created_at=self._clock.now(),
        )
        self._session.add(item)
        self._session.commit()
        return item

    def process_pending(self, *, limit: int = 20) -> int:
        """No provider adapter is configured, so never claim messages were sent.

        The outbox intentionally leaves pending rows unchanged until a real
        provider adapter is supplied and verified.
        """
        items = list(
            self._session.scalars(
                select(NotificationOutboxModel)
                .where(NotificationOutboxModel.status == NotificationStatus.PENDING)
                .limit(limit)
            ).all()
        )
        for item in items:
            item.attempt_count += 1
            item.last_error = "No notification provider is configured."
        self._session.commit()
        return len(items)
