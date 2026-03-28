from faststream.rabbit import RabbitBroker, RabbitQueue

from app.core.config import get_settings

settings = get_settings()
broker = RabbitBroker(settings.rabbitmq_url)
payments_queue = RabbitQueue(name=settings.payments_queue, durable=True)
payments_dlq_queue = RabbitQueue(name=settings.payments_dlq, durable=True)
