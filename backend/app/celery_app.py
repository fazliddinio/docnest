"""Celery application configuration."""

from celery import Celery
from kombu import Exchange, Queue

import app.models  # noqa: F401 — register SQLAlchemy mappers before tasks run
from app.core.config import settings

celery_app = Celery(
    "docnest",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks.document_tasks"],
)

default_exchange = Exchange("docnest", type="direct")
dead_letter_exchange = Exchange("docnest.dlx", type="direct")

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=settings.celery_index_time_limit,
    task_soft_time_limit=max(settings.celery_index_time_limit - 300, 600),
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_retry_delay=settings.celery_task_default_retry_delay,
    task_queues=(
        Queue("celery", default_exchange, routing_key="celery"),
        Queue(
            settings.celery_dead_letter_queue,
            dead_letter_exchange,
            routing_key="dead_letter",
        ),
    ),
    task_routes={
        "app.tasks.document_tasks.parse_document_task": {"queue": "celery"},
        "app.tasks.document_tasks.index_document_task": {"queue": "celery"},
    },
)

celery_app.conf.beat_schedule = {
    "cleanup-failed-documents": {
        "task": "app.tasks.document_tasks.cleanup_failed_documents",
        "schedule": 3600,
    },
}
