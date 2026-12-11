"""Razorpay test/sandbox adapter using server-side credentials only."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from urllib.request import Request, urlopen


class PaymentProviderError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class RazorpayOrder:
    order_id: str
    amount_cents: int
    currency: str
    key_id: str


class RazorpayAdapter:
    def __init__(
        self,
        *,
        key_id: str,
        key_secret: str,
        webhook_secret: str,
    ) -> None:
        self._key_id = key_id
        self._key_secret = key_secret
        self._webhook_secret = webhook_secret

    @property
    def configured(self) -> bool:
        return bool(self._key_id and self._key_secret)

    @property
    def key_id(self) -> str:
        return self._key_id

    def create_order(
        self,
        *,
        amount_cents: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> RazorpayOrder:
        if not self.configured:
            raise PaymentProviderError("Razorpay credentials are not configured.")
        amount_paise = amount_cents
        payload = json.dumps(
            {
                "amount": amount_paise,
                "currency": currency,
                "receipt": receipt[:40],
                "notes": notes,
            }
        ).encode("utf-8")
        credentials = base64.b64encode(f"{self._key_id}:{self._key_secret}".encode()).decode(
            "ascii"
        )
        request = Request(
            "https://api.razorpay.com/v1/orders",
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise PaymentProviderError("Razorpay order creation failed.") from exc
        order_id = data.get("id")
        if not isinstance(order_id, str) or not order_id:
            raise PaymentProviderError("Razorpay returned an invalid order.")
        return RazorpayOrder(
            order_id=order_id,
            amount_cents=amount_cents,
            currency=currency,
            key_id=self._key_id,
        )

    def verify_checkout(
        self,
        *,
        razorpay_order_id: str,
        razorpay_payment_id: str,
        razorpay_signature: str,
    ) -> bool:
        payload = f"{razorpay_order_id}|{razorpay_payment_id}".encode()
        expected = hmac.new(
            self._key_secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, razorpay_signature)

    def verify_webhook(self, *, raw_body: bytes, signature: str) -> bool:
        if not self._webhook_secret:
            return False
        expected = hmac.new(
            self._webhook_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def create_refund(
        self,
        *,
        provider_payment_id: str,
        amount_cents: int,
    ) -> str:
        if not self.configured:
            raise PaymentProviderError("Razorpay credentials are not configured.")
        payload = json.dumps({"amount": amount_cents}).encode("utf-8")
        credentials = base64.b64encode(f"{self._key_id}:{self._key_secret}".encode()).decode(
            "ascii"
        )
        request = Request(
            f"https://api.razorpay.com/v1/payments/{provider_payment_id}/refund",
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise PaymentProviderError("Razorpay refund request failed.") from exc
        refund_id = data.get("id")
        if not isinstance(refund_id, str) or not refund_id:
            raise PaymentProviderError("Razorpay returned an invalid refund.")
        return refund_id
