from datetime import UTC, datetime
from decimal import Decimal
import uuid

import pytest

from app.models.payment import Currency, Payment, PaymentStatus
from consumer import main as consumer_main


class FakeSession:
    def __init__(self, payment: Payment):
        self._payment = payment

    async def get(self, model, payment_id):
        if str(self._payment.id) == str(payment_id):
            return self._payment
        return None

    async def commit(self):
        return None


class FakeSessionFactory:
    def __init__(self, payment: Payment):
        self._payment = payment

    async def __aenter__(self):
        return FakeSession(self._payment)

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.mark.asyncio
async def test_consumer_moves_to_dlq_after_max_attempts(monkeypatch):
    payment = Payment(
        id=uuid.uuid4(),
        idempotency_key="idem-dlq",
        amount=Decimal("19.99"),
        currency=Currency.USD,
        description="dlq test",
        metadata_json={},
        webhook_url="https://example.com/webhook",
        status=PaymentStatus.pending,
        attempts=0,
        created_at=datetime.now(UTC),
    )

    published_messages = []

    async def fake_publish(message, queue):
        published_messages.append({"message": message, "queue": queue})

    async def fake_gateway() -> bool:
        return False

    async def fake_webhook(_payment: Payment) -> bool:
        return True

    monkeypatch.setattr(consumer_main, "AsyncSessionFactory", lambda: FakeSessionFactory(payment))
    monkeypatch.setattr(consumer_main.broker, "publish", fake_publish)
    monkeypatch.setattr(consumer_main, "emulate_payment_gateway", fake_gateway)
    monkeypatch.setattr(consumer_main, "send_webhook_with_retry", fake_webhook)

    await consumer_main.handle_new_payment({"payment_id": str(payment.id), "attempt": 3})

    assert payment.status == PaymentStatus.failed
    assert payment.attempts == 3
    assert len(published_messages) == 1
    assert published_messages[0]["message"]["payment_id"] == str(payment.id)
