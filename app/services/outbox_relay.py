import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select

from app.core.config import get_settings
from app.db.rabbit import broker, payments_queue
from app.db.session import AsyncSessionFactory
from app.models.outbox import Outbox, OutboxStatus

logger = logging.getLogger(__name__)
settings = get_settings()


async def run_outbox_relay(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            async with AsyncSessionFactory() as session:
                now = datetime.now(UTC)
                statement = (
                    select(Outbox)
                    .where(Outbox.status == OutboxStatus.pending)
                    .where(or_(Outbox.next_attempt_at.is_(None), Outbox.next_attempt_at <= now))
                    .order_by(Outbox.id)
                    .limit(settings.outbox_batch_size)
                )
                rows = (await session.execute(statement)).scalars().all()

                for row in rows:
                    try:
                        await broker.publish(row.payload, queue=payments_queue)
                        row.status = OutboxStatus.published
                        row.published_at = now
                        row.last_error = None
                    except Exception as exc:  # noqa: BLE001
                        row.attempts += 1
                        row.last_error = str(exc)
                        row.next_attempt_at = now + timedelta(seconds=2 ** min(row.attempts, 6))
                        logger.warning(
                            "Failed to publish outbox event",
                            extra={"outbox_id": row.id, "attempts": row.attempts, "error": str(exc)},
                        )

                if rows:
                    await session.commit()

        except Exception as exc:  # noqa: BLE001
            logger.exception("Outbox relay loop failed", extra={"error": str(exc)})

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.outbox_poll_interval_seconds)
        except asyncio.TimeoutError:
            continue
