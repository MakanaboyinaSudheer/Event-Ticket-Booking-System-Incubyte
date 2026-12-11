"""Core reservation, test-payment, ticket issuance and check-in use cases."""

from __future__ import annotations

import secrets
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.domain.bookings import BookingStatus
from app.domain.clock import Clock
from app.domain.errors import ForbiddenError, NotFoundError, ValidationError
from app.domain.records import EventStatus
from app.models.booking import BookingModel
from app.models.event import EventModel
from app.models.ticket_type import TicketTypeModel
from app.models.ticketing import (
    BookingItemModel,
    HoldStatus,
    IssuedTicketModel,
    IssuedTicketStatus,
    PaymentModel,
    PaymentStatus,
    RefundModel,
    RefundStatus,
    ReservationHoldModel,
    TicketCheckInModel,
)
from app.payments.razorpay import RazorpayAdapter, RazorpayOrder


def _public_id(prefix: str) -> str:
    return f"{prefix}{secrets.token_hex(12).upper()}"


class TicketingService:
    def __init__(self, *, session: Session, clock: Clock) -> None:
        self._session = session
        self._clock = clock

    def create_hold(
        self,
        *,
        user_id: int,
        event_id: int,
        ticket_type_id: int | None,
        quantity: int,
        ttl_seconds: int,
    ) -> ReservationHoldModel:
        if quantity < 1:
            raise ValidationError("Quantity must be at least 1.")

        event = self._session.get(EventModel, event_id)
        if event is None:
            raise NotFoundError(f"Event {event_id} was not found.")
        if event.status not in {EventStatus.PUBLISHED, EventStatus.BOOKING_OPEN}:
            raise ValidationError("This event does not accept reservations.")
        if event.starts_at <= self._clock.now():
            raise ValidationError("This event has already started.")

        unit_price_cents = event.price_cents
        if ticket_type_id is not None:
            ticket_type = self._session.get(TicketTypeModel, ticket_type_id)
            if ticket_type is None or ticket_type.event_id != event_id:
                raise NotFoundError("Ticket type was not found for this event.")
            if not ticket_type.is_active:
                raise ValidationError("This ticket type is inactive.")
            if ticket_type.available_quantity < quantity:
                raise ValidationError("Not enough tickets are available.")
            unit_price_cents = ticket_type.price_cents

        if event.seats_available < quantity:
            raise ValidationError("Not enough tickets are available.")

        event.seats_available -= quantity
        if ticket_type_id is not None:
            result = self._session.execute(
                update(TicketTypeModel)
                .where(
                    TicketTypeModel.id == ticket_type_id,
                    TicketTypeModel.available_quantity >= quantity,
                    TicketTypeModel.is_active.is_(True),
                )
                .values(available_quantity=TicketTypeModel.available_quantity - quantity)
            )
            if result.rowcount != 1:
                self._session.rollback()
                raise ValidationError("Not enough tickets are available.")

        hold = ReservationHoldModel(
            public_id=_public_id("HLD"),
            user_id=user_id,
            event_id=event_id,
            ticket_type_id=ticket_type_id,
            quantity=quantity,
            status=HoldStatus.HELD,
            expires_at=self._clock.now() + timedelta(seconds=ttl_seconds),
        )
        self._session.add(hold)
        self._session.flush()
        booking = BookingModel(
            user_id=user_id,
            event_id=event_id,
            tickets=quantity,
            unit_price_cents=unit_price_cents,
            total_cents=unit_price_cents * quantity,
            status=BookingStatus.PAYMENT_PENDING,
            booked_at=self._clock.now(),
            booking_reference=_public_id("BK"),
            expires_at=hold.expires_at,
        )
        self._session.add(booking)
        self._session.flush()
        hold.created_at = hold.created_at or self._clock.now()
        self._session.commit()
        return hold

    def expire_holds(self) -> int:
        now = self._clock.now()
        holds = list(
            self._session.scalars(
                select(ReservationHoldModel).where(
                    ReservationHoldModel.status == HoldStatus.HELD,
                    ReservationHoldModel.expires_at <= now,
                )
            ).all()
        )
        expired_count = 0
        for hold in holds:
            event = self._session.get(EventModel, hold.event_id)
            if event is not None:
                event.seats_available = min(
                    event.total_seats, event.seats_available + hold.quantity
                )
            if hold.ticket_type_id is not None:
                ticket_type = self._session.get(TicketTypeModel, hold.ticket_type_id)
                if ticket_type is not None:
                    ticket_type.available_quantity = min(
                        ticket_type.total_capacity,
                        ticket_type.available_quantity + hold.quantity,
                    )
            hold.status = HoldStatus.EXPIRED
            bookings = self._session.scalars(
                select(BookingModel).where(
                    BookingModel.user_id == hold.user_id,
                    BookingModel.event_id == hold.event_id,
                    BookingModel.status == BookingStatus.PAYMENT_PENDING,
                    BookingModel.expires_at == hold.expires_at,
                )
            ).all()
            for booking in bookings:
                booking.status = BookingStatus.EXPIRED
            expired_count += 1
        self._session.commit()
        return expired_count

    def release_hold(self, *, hold_public_id: str, user_id: int) -> ReservationHoldModel:
        hold = self._session.scalars(
            select(ReservationHoldModel).where(
                ReservationHoldModel.public_id == hold_public_id,
            )
        ).first()
        if hold is None:
            raise NotFoundError("Reservation hold was not found.")
        if hold.user_id != user_id:
            raise ForbiddenError("Only the reservation owner can release it.")
        if hold.status != HoldStatus.HELD:
            raise ValidationError("This reservation hold is no longer active.")

        hold.status = HoldStatus.RELEASED
        event = self._session.get(EventModel, hold.event_id)
        if event is not None:
            event.seats_available = min(event.total_seats, event.seats_available + hold.quantity)
        if hold.ticket_type_id is not None:
            ticket_type = self._session.get(TicketTypeModel, hold.ticket_type_id)
            if ticket_type is not None:
                ticket_type.available_quantity = min(
                    ticket_type.total_capacity,
                    ticket_type.available_quantity + hold.quantity,
                )
        self._session.commit()
        return hold

    def create_test_payment(
        self,
        *,
        hold_public_id: str,
        user_id: int,
        app_env: str,
    ) -> PaymentModel:
        if app_env not in {"test", "development"}:
            raise ValidationError("Real payment provider verification is required in production.")
        hold = self._session.scalars(
            select(ReservationHoldModel).where(ReservationHoldModel.public_id == hold_public_id)
        ).first()
        if hold is None:
            raise NotFoundError("Reservation hold was not found.")
        if hold.user_id != user_id:
            raise ForbiddenError("Only the reservation owner can pay for it.")
        if hold.status != HoldStatus.HELD:
            raise ValidationError("This reservation hold is no longer active.")
        if hold.expires_at <= self._clock.now():
            self.expire_holds()
            raise ValidationError("This reservation hold has expired.")

        event = self._session.get(EventModel, hold.event_id)
        if event is None:
            raise NotFoundError("Event was not found.")
        unit_price_cents = event.price_cents
        if hold.ticket_type_id is not None:
            ticket_type = self._session.get(TicketTypeModel, hold.ticket_type_id)
            if ticket_type is None:
                raise NotFoundError("Ticket type was not found.")
            unit_price_cents = ticket_type.price_cents

        booking = self._session.scalars(
            select(BookingModel).where(
                BookingModel.user_id == user_id,
                BookingModel.event_id == hold.event_id,
                BookingModel.status == BookingStatus.PAYMENT_PENDING,
                BookingModel.expires_at == hold.expires_at,
            )
        ).first()
        if booking is None:
            raise NotFoundError("Pending booking was not found.")

        payment = PaymentModel(
            booking_id=booking.id,
            provider="mock_test",
            provider_order_id=f"test_order_{secrets.token_hex(8)}",
            amount_cents=unit_price_cents * hold.quantity,
            currency="USD",
            status=PaymentStatus.CREATED,
        )
        self._session.add(payment)
        self._session.flush()
        self._session.commit()
        return payment

    def confirm_test_payment(
        self,
        *,
        hold_public_id: str,
        provider_payment_id: str,
        user_id: int,
        app_env: str,
    ) -> tuple[BookingModel, list[IssuedTicketModel]]:
        if app_env not in {"test", "development"}:
            raise ValidationError("Real payment confirmation is required in production.")
        hold = self._session.scalars(
            select(ReservationHoldModel).where(ReservationHoldModel.public_id == hold_public_id)
        ).first()
        if hold is None:
            raise NotFoundError("Reservation hold was not found.")
        if hold.user_id != user_id:
            raise ForbiddenError("Only the reservation owner can confirm it.")
        booking_for_replay = self._session.scalars(
            select(BookingModel).where(
                BookingModel.user_id == user_id,
                BookingModel.event_id == hold.event_id,
                BookingModel.status == BookingStatus.CONFIRMED,
                BookingModel.expires_at == hold.expires_at,
            )
        ).first()
        if booking_for_replay is not None:
            payment_for_replay = self._session.scalars(
                select(PaymentModel).where(
                    PaymentModel.booking_id == booking_for_replay.id,
                    PaymentModel.status == PaymentStatus.SUCCEEDED,
                )
            ).first()
            if (
                payment_for_replay is not None
                and payment_for_replay.provider_payment_id == provider_payment_id
            ):
                existing_tickets = list(
                    self._session.scalars(
                        select(IssuedTicketModel).where(
                            IssuedTicketModel.booking_id == booking_for_replay.id
                        )
                    ).all()
                )
                return booking_for_replay, existing_tickets
        if hold.status != HoldStatus.HELD:
            raise ValidationError("This reservation hold is no longer active.")
        if hold.expires_at <= self._clock.now():
            self.expire_holds()
            raise ValidationError("This reservation hold has expired.")

        booking = self._session.scalars(
            select(BookingModel).where(
                BookingModel.user_id == user_id,
                BookingModel.event_id == hold.event_id,
                BookingModel.status == BookingStatus.PAYMENT_PENDING,
                BookingModel.expires_at == hold.expires_at,
            )
        ).first()
        if booking is None:
            raise NotFoundError("Pending booking was not found.")

        payment = self._session.scalars(
            select(PaymentModel).where(
                PaymentModel.booking_id == booking.id,
                PaymentModel.status == PaymentStatus.CREATED,
            )
        ).first()
        if payment is None:
            raise NotFoundError("A test payment order was not found.")
        if payment.provider_payment_id == provider_payment_id:
            existing_tickets = list(
                self._session.scalars(
                    select(IssuedTicketModel).where(IssuedTicketModel.booking_id == booking.id)
                ).all()
            )
            return booking, existing_tickets

        payment.provider_payment_id = provider_payment_id
        payment.status = PaymentStatus.SUCCEEDED
        booking.status = BookingStatus.CONFIRMED
        hold.status = HoldStatus.CONFIRMED

        ticket_type_name = "General Admission"
        if hold.ticket_type_id is not None:
            ticket_type = self._session.get(TicketTypeModel, hold.ticket_type_id)
            if ticket_type is not None:
                ticket_type_name = ticket_type.name

        existing_tickets = list(
            self._session.scalars(
                select(IssuedTicketModel).where(IssuedTicketModel.booking_id == booking.id)
            ).all()
        )
        if existing_tickets:
            self._session.commit()
            return booking, existing_tickets

        item = BookingItemModel(
            booking_id=booking.id,
            ticket_type_id=hold.ticket_type_id,
            ticket_type_name=ticket_type_name,
            quantity=hold.quantity,
            unit_price_cents=booking.unit_price_cents,
            total_cents=booking.total_cents,
            currency="USD",
        )
        self._session.add(item)

        issued: list[IssuedTicketModel] = []
        for _ in range(hold.quantity):
            public_id = _public_id("TKT")
            qr_token_hash = secrets.token_hex(32)
            issued.append(
                IssuedTicketModel(
                    public_id=public_id,
                    qr_token_hash=qr_token_hash,
                    booking_id=booking.id,
                    event_id=hold.event_id,
                    ticket_type_name=ticket_type_name,
                    status=IssuedTicketStatus.VALID,
                    issued_at=self._clock.now(),
                )
            )
        self._session.add_all(issued)
        self._session.commit()
        return booking, issued

    def create_razorpay_order(
        self,
        *,
        hold_public_id: str,
        user_id: int,
        adapter: RazorpayAdapter,
    ) -> tuple[PaymentModel, RazorpayOrder]:
        hold = self._session.scalars(
            select(ReservationHoldModel).where(ReservationHoldModel.public_id == hold_public_id)
        ).first()
        if hold is None:
            raise NotFoundError("Reservation hold was not found.")
        if hold.user_id != user_id:
            raise ForbiddenError("Only the reservation owner can pay for it.")
        if hold.status != HoldStatus.HELD:
            raise ValidationError("This reservation hold is no longer active.")
        if hold.expires_at <= self._clock.now():
            self.expire_holds()
            raise ValidationError("This reservation hold has expired.")

        booking = self._session.scalars(
            select(BookingModel).where(
                BookingModel.user_id == user_id,
                BookingModel.event_id == hold.event_id,
                BookingModel.status == BookingStatus.PAYMENT_PENDING,
                BookingModel.expires_at == hold.expires_at,
            )
        ).first()
        if booking is None:
            raise NotFoundError("Pending booking was not found.")

        existing = self._session.scalars(
            select(PaymentModel).where(
                PaymentModel.booking_id == booking.id,
                PaymentModel.provider == "razorpay",
            )
        ).first()
        if existing is not None and existing.provider_order_id:
            return (
                existing,
                RazorpayOrder(
                    order_id=existing.provider_order_id,
                    amount_cents=existing.amount_cents,
                    currency=existing.currency,
                    key_id=adapter.key_id,
                ),
            )

        adapter_order = adapter.create_order(
            amount_cents=booking.total_cents,
            currency="INR",
            receipt=booking.booking_reference or f"BK{booking.id}",
            notes={"hold_public_id": hold.public_id, "booking_id": str(booking.id)},
        )
        payment = PaymentModel(
            booking_id=booking.id,
            provider="razorpay",
            provider_order_id=adapter_order.order_id,
            amount_cents=booking.total_cents,
            currency="INR",
            status=PaymentStatus.PENDING,
        )
        self._session.add(payment)
        self._session.commit()
        return payment, adapter_order

    def confirm_provider_payment(
        self,
        *,
        provider_order_id: str,
        provider_payment_id: str,
        user_id: int,
    ) -> tuple[BookingModel, list[IssuedTicketModel]]:
        payment = self._session.scalars(
            select(PaymentModel).where(
                PaymentModel.provider == "razorpay",
                PaymentModel.provider_order_id == provider_order_id,
            )
        ).first()
        if payment is None:
            raise NotFoundError("Payment order was not found.")

        booking = self._session.get(BookingModel, payment.booking_id)
        if booking is None:
            raise NotFoundError("Booking was not found.")
        if booking.user_id != user_id:
            raise ForbiddenError("Only the booking owner can confirm this payment.")

        hold = self._session.scalars(
            select(ReservationHoldModel).where(
                ReservationHoldModel.user_id == booking.user_id,
                ReservationHoldModel.event_id == booking.event_id,
                ReservationHoldModel.expires_at == booking.expires_at,
            )
        ).first()
        if hold is None:
            raise NotFoundError("Reservation hold was not found.")
        if hold.expires_at <= self._clock.now() and payment.status != PaymentStatus.SUCCEEDED:
            self.expire_holds()
            raise ValidationError("This reservation hold has expired.")

        existing_tickets = list(
            self._session.scalars(
                select(IssuedTicketModel).where(IssuedTicketModel.booking_id == booking.id)
            ).all()
        )
        if payment.status == PaymentStatus.SUCCEEDED and existing_tickets:
            return booking, existing_tickets

        payment.provider_payment_id = provider_payment_id
        payment.status = PaymentStatus.SUCCEEDED
        booking.status = BookingStatus.CONFIRMED
        hold.status = HoldStatus.CONFIRMED

        ticket_type_name = "General Admission"
        if hold.ticket_type_id is not None:
            ticket_type = self._session.get(TicketTypeModel, hold.ticket_type_id)
            if ticket_type is not None:
                ticket_type_name = ticket_type.name

        issued: list[IssuedTicketModel] = []
        for _ in range(hold.quantity):
            public_id = _public_id("TKT")
            issued.append(
                IssuedTicketModel(
                    public_id=public_id,
                    qr_token_hash=secrets.token_hex(32),
                    booking_id=booking.id,
                    event_id=hold.event_id,
                    ticket_type_name=ticket_type_name,
                    status=IssuedTicketStatus.VALID,
                    issued_at=self._clock.now(),
                )
            )
        self._session.add_all(issued)
        self._session.commit()
        return booking, issued

    def confirm_webhook_payment(
        self,
        *,
        provider_order_id: str,
        provider_payment_id: str,
    ) -> tuple[BookingModel, list[IssuedTicketModel]]:
        payment = self._session.scalars(
            select(PaymentModel).where(
                PaymentModel.provider == "razorpay",
                PaymentModel.provider_order_id == provider_order_id,
            )
        ).first()
        if payment is None:
            raise NotFoundError("Payment order was not found.")
        booking = self._session.get(BookingModel, payment.booking_id)
        if booking is None:
            raise NotFoundError("Booking was not found.")
        hold = self._session.scalars(
            select(ReservationHoldModel).where(
                ReservationHoldModel.user_id == booking.user_id,
                ReservationHoldModel.event_id == booking.event_id,
                ReservationHoldModel.expires_at == booking.expires_at,
            )
        ).first()
        if hold is None:
            raise NotFoundError("Reservation hold was not found.")

        existing = list(
            self._session.scalars(
                select(IssuedTicketModel).where(IssuedTicketModel.booking_id == booking.id)
            ).all()
        )
        if payment.status == PaymentStatus.SUCCEEDED and existing:
            return booking, existing
        if hold.expires_at <= self._clock.now():
            self.expire_holds()
            raise ValidationError("The reservation hold expired before payment capture.")

        payment.provider_payment_id = provider_payment_id
        payment.status = PaymentStatus.SUCCEEDED
        booking.status = BookingStatus.CONFIRMED
        hold.status = HoldStatus.CONFIRMED

        ticket_type_name = "General Admission"
        if hold.ticket_type_id is not None:
            ticket_type = self._session.get(TicketTypeModel, hold.ticket_type_id)
            if ticket_type is not None:
                ticket_type_name = ticket_type.name

        issued: list[IssuedTicketModel] = []
        for _ in range(hold.quantity):
            issued.append(
                IssuedTicketModel(
                    public_id=_public_id("TKT"),
                    qr_token_hash=secrets.token_hex(32),
                    booking_id=booking.id,
                    event_id=hold.event_id,
                    ticket_type_name=ticket_type_name,
                    status=IssuedTicketStatus.VALID,
                    issued_at=self._clock.now(),
                )
            )
        self._session.add_all(issued)
        self._session.commit()
        return booking, issued

    def mark_payment_failed(
        self,
        *,
        provider_order_id: str,
    ) -> bool:
        payment = self._session.scalars(
            select(PaymentModel).where(
                PaymentModel.provider == "razorpay",
                PaymentModel.provider_order_id == provider_order_id,
            )
        ).first()
        if payment is None:
            return False
        payment.status = PaymentStatus.FAILED
        booking = self._session.get(BookingModel, payment.booking_id)
        if booking is not None:
            booking.status = BookingStatus.FAILED
        hold = (
            self._session.scalars(
                select(ReservationHoldModel).where(
                    ReservationHoldModel.user_id == booking.user_id,
                    ReservationHoldModel.event_id == booking.event_id,
                    ReservationHoldModel.expires_at == booking.expires_at,
                )
            ).first()
            if booking is not None
            else None
        )
        if hold is not None and hold.status == HoldStatus.HELD:
            hold.status = HoldStatus.RELEASED
            event = self._session.get(EventModel, hold.event_id)
            if event is not None:
                event.seats_available = min(
                    event.total_seats,
                    event.seats_available + hold.quantity,
                )
        self._session.commit()
        return True

    def reconcile_refund(
        self,
        *,
        provider_refund_id: str,
        provider_payment_id: str,
        succeeded: bool,
    ) -> bool:
        payment = self._session.scalars(
            select(PaymentModel).where(
                PaymentModel.provider == "razorpay",
                PaymentModel.provider_payment_id == provider_payment_id,
            )
        ).first()
        if payment is None:
            return False
        refund = self._session.scalars(
            select(RefundModel).where(RefundModel.payment_id == payment.id)
        ).first()
        if refund is None:
            return False
        refund.provider_refund_id = provider_refund_id
        refund.status = RefundStatus.SUCCEEDED if succeeded else RefundStatus.FAILED
        payment.status = PaymentStatus.REFUND_PENDING if not succeeded else PaymentStatus.REFUNDED
        booking = self._session.get(BookingModel, payment.booking_id)
        if booking is not None:
            booking.status = (
                BookingStatus.REFUND_PENDING if not succeeded else BookingStatus.REFUNDED
            )
        self._session.commit()
        return True

    def list_tickets_for_booking(
        self,
        *,
        booking_id: int,
        user_id: int,
    ) -> list[IssuedTicketModel]:
        booking = self._session.get(BookingModel, booking_id)
        if booking is None:
            raise NotFoundError("Booking was not found.")
        if booking.user_id != user_id:
            raise ForbiddenError("Only the booking owner can view these tickets.")
        return list(
            self._session.scalars(
                select(IssuedTicketModel).where(IssuedTicketModel.booking_id == booking_id)
            ).all()
        )

    def check_in_ticket(
        self,
        *,
        ticket_public_id: str,
        event_id: int,
        staff_user_id: int,
    ) -> tuple[str, IssuedTicketModel | None]:
        ticket = self._session.scalars(
            select(IssuedTicketModel).where(IssuedTicketModel.public_id == ticket_public_id)
        ).first()
        if ticket is None:
            return "INVALID_TICKET", None
        if ticket.event_id != event_id:
            return "WRONG_EVENT", ticket
        if ticket.status == IssuedTicketStatus.CANCELLED:
            return "CANCELLED", ticket
        if ticket.status == IssuedTicketStatus.REFUNDED:
            return "REFUND", ticket
        if ticket.status != IssuedTicketStatus.VALID:
            return "INVALID_TICKET", ticket
        if ticket.checked_in_at is not None:
            return "ALREADY_USED", ticket

        booking = self._session.get(BookingModel, ticket.booking_id)
        if booking is None or booking.status != BookingStatus.CONFIRMED:
            return "INVALID_TICKET", ticket

        existing = self._session.get(TicketCheckInModel, ticket.id)
        if existing is not None:
            return "ALREADY_USED", ticket
        check_in = TicketCheckInModel(
            ticket_id=ticket.id,
            event_id=event_id,
            staff_user_id=staff_user_id,
            checked_in_at=self._clock.now(),
        )
        ticket.checked_in_at = check_in.checked_in_at
        self._session.add(check_in)
        try:
            self._session.commit()
        except Exception:
            self._session.rollback()
            return "ALREADY_USED", ticket
        return "VALID_TICKET", ticket
