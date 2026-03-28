import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.health import router as health_router
from app.api.v1.payments import router as payments_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.rabbit import broker
from app.services.outbox_relay import run_outbox_relay

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    logger.info("Starting API service")
    stop_event: asyncio.Event | None = None
    outbox_task: asyncio.Task | None = None

    if settings.app_env != "test":
        await broker.start()
        stop_event = asyncio.Event()
        outbox_task = asyncio.create_task(run_outbox_relay(stop_event))

    try:
        yield
    finally:
        if stop_event:
            stop_event.set()
        if outbox_task:
            await outbox_task
        if settings.app_env != "test":
            await broker.close()
        logger.info("API service stopped")


app = FastAPI(title="Async Payments Service", version="0.1.0", lifespan=lifespan)
app.include_router(health_router)
app.include_router(payments_router)
