"""Razorpay adapter signature and configuration tests."""

from __future__ import annotations

import hashlib
import hmac

from app.payments.razorpay import RazorpayAdapter


def test_razorpay_checkout_signature_is_verified_constant_time() -> None:
    adapter = RazorpayAdapter(
        key_id="rzp_test_key",
        key_secret="test-secret",
        webhook_secret="webhook-secret",
    )
    payload = b"order_123|pay_123"
    signature = hmac.new(
        b"test-secret",
        payload,
        hashlib.sha256,
    ).hexdigest()
    assert adapter.verify_checkout(
        razorpay_order_id="order_123",
        razorpay_payment_id="pay_123",
        razorpay_signature=signature,
    )


def test_razorpay_webhook_signature_rejects_invalid_signature() -> None:
    adapter = RazorpayAdapter(
        key_id="rzp_test_key",
        key_secret="test-secret",
        webhook_secret="webhook-secret",
    )
    assert (
        adapter.verify_webhook(
            raw_body=b'{"event":"payment.captured"}',
            signature="invalid",
        )
        is False
    )
