import asyncio
import logging
from datetime import UTC, datetime

from faststream import FastStream
from faststream.rabbit import RabbitBroker, RabbitQueue

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import AsyncSessionFactory
from app.models.payment import Payment, PaymentStatus
from app.services.webhook import send_webhook_with_retry
from consumer.gateway import emulate_payment_gateway

settings = get_settings()
broker = RabbitBroker(settings.rabbitmq_url)
payments_queue = RabbitQueue(name=settings.payments_queue, durable=True)
payments_dlq_queue = RabbitQueue(name=settings.payments_dlq, durable=True)
app = FastStream(broker)
logger = logging.getLogger(__name__)


async def _requeue_with_delay(message: dict, next_attempt: int, current_attempt: int) -> None:
    delay_seconds = 2 ** current_attempt
    await asyncio.sleep(delay_seconds)
    retry_message = dict(message)
    retry_message["attempt"] = next_attempt
    await broker.publish(retry_message, queue=payments_queue)


@app.on_startup
async def on_startup() -> None:
    configure_logging()
    logger.info("Consumer started")


@app.on_shutdown
async def on_shutdown() -> None:
    logger.info("Consumer stopped")


@broker.subscriber(payments_queue)
async def handle_new_payment(message: dict) -> None:
    payment_id = message.get("payment_id")
    attempt = int(message.get("attempt", 1))

    if not payment_id:
        logger.warning("Message without payment_id")
        return

    async with AsyncSessionFactory() as session:
        payment = await session.get(Payment, payment_id)
        if not payment:
            logger.warning("Payment not found", extra={"payment_id": payment_id})
            return

        if payment.status in {PaymentStatus.succeeded, PaymentStatus.failed}:
            logger.info("Payment already finalized", extra={"payment_id": payment_id})
            return

        try:
            is_success = await emulate_payment_gateway()
            if not is_success:
                raise RuntimeError("Gateway rejected payment")

            payment.status = PaymentStatus.succeeded
            payment.attempts = attempt
            payment.last_error = None
            payment.processed_at = datetime.now(UTC)
            await session.commit()
            await send_webhook_with_retry(payment)
            logger.info("Payment succeeded", extra={"payment_id": payment_id, "attempt": attempt})

        except Exception as exc:  # noqa: BLE001
            if attempt < settings.payment_max_retry:
                payment.attempts = attempt
                payment.last_error = str(exc)
                await session.commit()
                await _requeue_with_delay(message, next_attempt=attempt + 1, current_attempt=attempt)
                logger.warning(
                    "Payment processing retry",
                    extra={"payment_id": payment_id, "attempt": attempt, "error": str(exc)},
                )
                return

            payment.status = PaymentStatus.failed
            payment.attempts = attempt
            payment.last_error = str(exc)
            payment.processed_at = datetime.now(UTC)
            await session.commit()

            await send_webhook_with_retry(payment)
            await broker.publish(
                {
                    "payment_id": payment_id,
                    "attempt": attempt,
                    "error": str(exc),
                    "failed_at": datetime.now(UTC).isoformat(),
                },
                queue=payments_dlq_queue,
            )
            logger.error(
                "Payment moved to DLQ",
                extra={"payment_id": payment_id, "attempt": attempt, "error": str(exc)},
            )
