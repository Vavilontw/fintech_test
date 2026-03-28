# Сервис асинхронного процессинга платежей

Микросервис принимает платеж, сохраняет его в БД, публикует событие в очередь и обрабатывает платеж асинхронно через отдельный consumer.

После обработки сервис отправляет webhook на URL клиента и обновляет финальный статус платежа.

## Стек технологий

- Python 3.12+
- FastAPI
- Pydantic v2
- SQLAlchemy 2.0 (async)
- PostgreSQL
- RabbitMQ
- FastStream (Rabbit)
- Alembic
- Docker и Docker Compose
- Pytest

## Что реализовано

- API:
  - POST /api/v1/payments
  - GET /api/v1/payments/{payment_id}
- Авторизация по заголовку X-API-Key
- Идемпотентность по заголовку Idempotency-Key
- Outbox pattern для гарантированной публикации событий
- Асинхронный consumer для обработки платежей
- Эмуляция внешнего шлюза: задержка 2-5 секунд, 90 процентов успеха, 10 процентов ошибки
- Retry обработки сообщений: 3 попытки с экспоненциальной задержкой
- Dead Letter Queue: payments.dlq
- Retry отправки webhook: 3 попытки с экспоненциальной задержкой
- Alembic миграции для таблиц payments и outbox

## Основные сущности

Payment:
- id
- amount
- currency
- description
- metadata
- status
- idempotency_key
- webhook_url
- created_at
- processed_at
- attempts
- last_error

Outbox:
- id
- payment_id
- event_type
- payload
- status
- attempts
- next_attempt_at
- published_at
- last_error
- created_at

## Быстрый запуск через Docker

Требования:
- Docker
- Docker Compose

Шаги:

1. Перейдите в корень проекта.
2. Убедитесь, что есть файл .env. При необходимости скопируйте шаблон:

    cp .env.example .env

3. Поднимите сервисы:

    docker compose up --build -d

4. Проверьте состояние контейнеров:

    docker compose ps

5. Проверьте health endpoint:

    curl http://localhost:8000/health

Доступные сервисы:
- API: http://localhost:8000
- Swagger: http://localhost:8000/docs
- RabbitMQ UI: http://localhost:15672

## Локальный запуск без Docker

Требования:
- Python 3.12+
- Доступные PostgreSQL и RabbitMQ

Шаги:

1. Создайте и активируйте виртуальное окружение.
2. Установите зависимости:

    pip install -r requirements.txt

3. Настройте переменные окружения в .env.
4. Примените миграции:

    alembic upgrade head

5. Запустите API:

    uvicorn app.main:app --host 0.0.0.0 --port 8000

6. В отдельном терминале запустите consumer:

    faststream run consumer.main:app

## Переменные окружения

Основные параметры в файле .env:

- APP_ENV
- API_KEY
- POSTGRES_USER
- POSTGRES_PASSWORD
- POSTGRES_DB
- POSTGRES_HOST
- POSTGRES_PORT
- RABBITMQ_USER
- RABBITMQ_PASSWORD
- RABBITMQ_HOST
- RABBITMQ_PORT
- RABBITMQ_VHOST
- OUTBOX_POLL_INTERVAL_SECONDS
- OUTBOX_BATCH_SIZE
- PAYMENT_MAX_RETRY
- WEBHOOK_MAX_RETRY

Пример шаблона есть в файле .env.example.

## Примеры запросов

Создание платежа:

    curl -X POST "http://localhost:8000/api/v1/payments" \
      -H "Content-Type: application/json" \
      -H "X-API-Key: super-secret-api-key" \
      -H "Idempotency-Key: demo-key-001" \
      -d '{
        "amount": "199.99",
        "currency": "USD",
        "description": "Test payment",
        "metadata": {"order_id": "ord-001"},
        "webhook_url": "http://localhost:9999/webhook"
      }'

Получение платежа:

    curl -X GET "http://localhost:8000/api/v1/payments/<payment_id>" \
      -H "X-API-Key: super-secret-api-key"

## Проверка идемпотентности

1. Отправьте POST /api/v1/payments с Idempotency-Key = demo-key-001.
2. Повторите тот же запрос с тем же Idempotency-Key.
3. Оба ответа должны содержать одинаковый payment_id.

## Тесты

Запуск тестов:

    pytest -q

## Структура проекта

- app
  - api
  - core
  - db
  - models
  - schemas
  - services
- consumer
- alembic
- tests
- docker-compose.yml
- Dockerfile
