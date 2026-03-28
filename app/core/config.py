from functools import lru_cache
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "dev"
    api_key: str = "super-secret-api-key"

    postgres_user: str = "payments"
    postgres_password: str = "payments"
    postgres_db: str = "payments"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    rabbitmq_user: str = "guest"
    rabbitmq_password: str = "guest"
    rabbitmq_host: str = "localhost"
    rabbitmq_port: int = 5672
    rabbitmq_vhost: str = "/"

    outbox_poll_interval_seconds: int = 2
    outbox_batch_size: int = 50
    payment_max_retry: int = 3
    webhook_max_retry: int = 3

    payments_queue: str = "payments.new"
    payments_dlq: str = "payments.dlq"

    @property
    def database_url_async(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def database_url_sync(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def rabbitmq_url(self) -> str:
        vhost = self.rabbitmq_vhost.strip("/")
        suffix = "/" if not vhost else f"/{quote_plus(vhost)}"
        return (
            f"amqp://{quote_plus(self.rabbitmq_user)}:{quote_plus(self.rabbitmq_password)}@"
            f"{self.rabbitmq_host}:{self.rabbitmq_port}{suffix}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
