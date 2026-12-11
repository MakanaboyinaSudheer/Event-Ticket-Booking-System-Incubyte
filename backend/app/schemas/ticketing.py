"""Schemas for holds, payments, tickets and check-in."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CreateHoldRequest(BaseModel):
    event_id: int = Field(gt=0)
    ticket_type_id: int | None = None
    quantity: int = Field(ge=1)
    ttl_seconds: int = Field(default=600, ge=60, le=3600)


class ReservationHoldResponse(BaseModel):
    public_id: str
    event_id: int
    ticket_type_id: int | None
    quantity: int
    status: str
    expires_at: datetime


class PaymentOrderRequest(BaseModel):
    hold_public_id: str = Field(min_length=1, max_length=64)


class PaymentOrderResponse(BaseModel):
    payment_id: int
    provider: str
    provider_order_id: str
    amount_cents: int
    currency: str
    status: str


class TestPaymentConfirmRequest(BaseModel):
    hold_public_id: str
    provider_payment_id: str = Field(min_length=1, max_length=128)


class IssuedTicketResponse(BaseModel):
    public_id: str
    booking_id: int
    event_id: int
    ticket_type_name: str
    status: str
    issued_at: datetime
    checked_in_at: datetime | None


class CheckInRequest(BaseModel):
    ticket_public_id: str = Field(min_length=1, max_length=64)
    event_id: int


class RazorpayOrderRequest(BaseModel):
    hold_public_id: str = Field(min_length=1, max_length=64)


class RazorpayOrderResponse(BaseModel):
    provider_order_id: str
    amount_cents: int
    currency: str
    key_id: str


class RazorpayVerifyRequest(BaseModel):
    razorpay_order_id: str = Field(min_length=1, max_length=128)
    razorpay_payment_id: str = Field(min_length=1, max_length=128)
    razorpay_signature: str = Field(min_length=1, max_length=256)
