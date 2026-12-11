"""Razorpay adapter signature and configuration tests."""

from __future__ import annotations

import hashlib
import hmac
import json
from unittest.mock import MagicMock, patch

import pytest

from app.payments.razorpay import PaymentProviderError, RazorpayAdapter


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


def test_razorpay_adapter_requires_credentials_for_provider_calls() -> None:
    adapter = RazorpayAdapter(
        key_id="",
        key_secret="",
        webhook_secret="",
    )
    assert adapter.configured is False
    assert adapter.key_id == ""
    with pytest.raises(PaymentProviderError):
        adapter.create_order(
            amount_cents=100,
            currency="INR",
            receipt="BK1",
            notes={"booking_id": "1"},
        )
    with pytest.raises(PaymentProviderError):
        adapter.create_refund(
            provider_payment_id="pay_1",
            amount_cents=100,
        )


def test_razorpay_provider_http_order_and_refund_paths() -> None:
    adapter = RazorpayAdapter(
        key_id="rzp_test_key",
        key_secret="test-secret",
        webhook_secret="webhook-secret",
    )
    response = MagicMock()
    response.__enter__.return_value.read.return_value = json.dumps({"id": "order_mock"}).encode(
        "utf-8"
    )

    with patch("app.payments.razorpay.urlopen", return_value=response):
        order = adapter.create_order(
            amount_cents=5000,
            currency="INR",
            receipt="BK1",
            notes={"booking_id": "1"},
        )
    assert order.order_id == "order_mock"

    refund_response = MagicMock()
    refund_response.__enter__.return_value.read.return_value = json.dumps(
        {"id": "rfnd_mock"}
    ).encode("utf-8")
    with patch("app.payments.razorpay.urlopen", return_value=refund_response):
        refund_id = adapter.create_refund(
            provider_payment_id="pay_mock",
            amount_cents=5000,
        )
    assert refund_id == "rfnd_mock"
