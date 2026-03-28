from datetime import UTC, datetime
from decimal import Decimal
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outbox import Outbox
from app.models.payment import Payment, PaymentStatus
from app.schemas.payment import PaymentCreateRequest


def _serialize_payment_event(payment: Payment) -> dict:
    return {
        "payment_id": str(payment.id),
        "amount": str(payment.amount),
        "currency": payment.currency.value,
        "description": payment.description,
        "metadata": payment.metadata_json,
        "webhook_url": payment.webhook_url,
        "status": payment.status.value,
        "created_at": payment.created_at.isoformat() if payment.created_at else datetime.now(UTC).isoformat(),
    }


async def get_payment_by_id(session: AsyncSession, payment_id: uuid.UUID) -> Payment | None:
    return await session.get(Payment, payment_id)


async def get_payment_by_idempotency_key(session: AsyncSession, key: str) -> Payment | None:
    statement = select(Payment).where(Payment.idempotency_key == key)
    result = await session.execute(statement)
    return result.scalar_one_or_none()


async def create_payment(
    session: AsyncSession,
    payload: PaymentCreateRequest,
    idempotency_key: str,
) -> tuple[Payment, bool]:
    existing = await get_payment_by_idempotency_key(session, idempotency_key)
    if existing:
        return existing, False

    payment = Payment(
        idempotency_key=idempotency_key,
        amount=Decimal(payload.amount),
        currency=payload.currency,
        description=payload.description,
        metadata_json=payload.metadata,
        webhook_url=str(payload.webhook_url),
        status=PaymentStatus.pending,
    )
    session.add(payment)

    try:
        await session.flush()
        outbox = Outbox(
            payment_id=payment.id,
            event_type="payment.created",
            payload=_serialize_payment_event(payment),
        )
        session.add(outbox)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing_after_conflict = await get_payment_by_idempotency_key(session, idempotency_key)
        if existing_after_conflict:
            return existing_after_conflict, False
        raise

    await session.refresh(payment)
    return payment, True


async def mark_payment_result(
    session: AsyncSession,
    payment: Payment,
    is_success: bool,
    attempt: int,
    error: str | None,
) -> Payment:
    payment.attempts = attempt
    payment.processed_at = datetime.now(UTC)
    payment.last_error = error
    payment.status = PaymentStatus.succeeded if is_success else PaymentStatus.failed
    await session.commit()
    await session.refresh(payment)
    return payment
