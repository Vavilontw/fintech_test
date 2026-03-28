import asyncio
import logging

import httpx

from app.core.config import get_settings
from app.models.payment import Payment

logger = logging.getLogger(__name__)
settings = get_settings()


async def send_webhook_with_retry(payment: Payment) -> bool:
    payload = {
        "payment_id": str(payment.id),
        "status": payment.status.value,
        "amount": str(payment.amount),
        "currency": payment.currency.value,
        "description": payment.description,
        "metadata": payment.metadata_json,
        "processed_at": payment.processed_at.isoformat() if payment.processed_at else None,
        "attempts": payment.attempts,
        "error": payment.last_error,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        for attempt in range(1, settings.webhook_max_retry + 1):
            try:
                response = await client.post(str(payment.webhook_url), json=payload)
                if 200 <= response.status_code < 300:
                    return True
                logger.warning(
                    "Webhook call returned non-2xx",
                    extra={
                        "payment_id": str(payment.id),
                        "status_code": response.status_code,
                        "attempt": attempt,
                    },
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Webhook call failed",
                    extra={"payment_id": str(payment.id), "attempt": attempt, "error": str(exc)},
                )

            if attempt < settings.webhook_max_retry:
                await asyncio.sleep(2 ** (attempt - 1))

    return False
