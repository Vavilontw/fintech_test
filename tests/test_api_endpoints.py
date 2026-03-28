from datetime import UTC, datetime
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient

from app.db.session import get_db_session
from app.main import app
from app.models.payment import Currency, Payment, PaymentStatus


async def _override_db_session():
    yield None


app.dependency_overrides[get_db_session] = _override_db_session


def _build_payment() -> Payment:
    return Payment(
        id=uuid.uuid4(),
        idempotency_key="idem-1",
        amount=Decimal("100.00"),
        currency=Currency.USD,
        description="test",
        metadata_json={"order_id": "123"},
        webhook_url="https://example.com/webhook",
        status=PaymentStatus.pending,
        attempts=0,
        created_at=datetime.now(UTC),
    )


def test_create_payment_returns_202(monkeypatch):
    fake_payment = _build_payment()

    async def fake_create_payment(session, payload, idempotency_key):
        return fake_payment, True

    monkeypatch.setattr("app.api.v1.payments.create_payment", fake_create_payment)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/payments",
            headers={"X-API-Key": "super-secret-api-key", "Idempotency-Key": "idem-1"},
            json={
                "amount": "100.00",
                "currency": "USD",
                "description": "Demo",
                "metadata": {"order_id": "123"},
                "webhook_url": "https://example.com/webhook",
            },
        )

    assert response.status_code == 202
    body = response.json()
    assert body["payment_id"] == str(fake_payment.id)
    assert body["status"] == "pending"


def test_idempotency_returns_same_payment(monkeypatch):
    known_id = uuid.uuid4()

    async def fake_create_payment(session, payload, idempotency_key):
        payment = _build_payment()
        payment.id = known_id
        return payment, False

    monkeypatch.setattr("app.api.v1.payments.create_payment", fake_create_payment)

    with TestClient(app) as client:
        first = client.post(
            "/api/v1/payments",
            headers={"X-API-Key": "super-secret-api-key", "Idempotency-Key": "idem-same"},
            json={
                "amount": "100.00",
                "currency": "USD",
                "description": "Demo",
                "metadata": {},
                "webhook_url": "https://example.com/webhook",
            },
        )
        second = client.post(
            "/api/v1/payments",
            headers={"X-API-Key": "super-secret-api-key", "Idempotency-Key": "idem-same"},
            json={
                "amount": "100.00",
                "currency": "USD",
                "description": "Demo",
                "metadata": {},
                "webhook_url": "https://example.com/webhook",
            },
        )

    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["payment_id"] == second.json()["payment_id"] == str(known_id)


def test_invalid_api_key_returns_401(monkeypatch):
    async def fake_create_payment(session, payload, idempotency_key):
        return _build_payment(), True

    monkeypatch.setattr("app.api.v1.payments.create_payment", fake_create_payment)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/payments",
            headers={"X-API-Key": "wrong-key", "Idempotency-Key": "idem-2"},
            json={
                "amount": "100.00",
                "currency": "USD",
                "description": "Demo",
                "metadata": {},
                "webhook_url": "https://example.com/webhook",
            },
        )

    assert response.status_code == 401
