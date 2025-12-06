"""Celery application configuration."""

from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "docnest",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks.document_tasks"],
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max per task
    task_soft_time_limit=3000,  # 50 minutes soft limit
    worker_prefetch_multiplier=1,  # Disable prefetching for fair distribution
    task_acks_late=True,  # Acknowledge after task completion
    task_reject_on_worker_lost=True,  # Requeue if worker dies
)

# Beat schedule for periodic tasks
celery_app.conf.beat_schedule = {
    "cleanup-failed-documents": {
        "task": "app.tasks.document_tasks.cleanup_failed_documents",
        "schedule": 3600,  # Every hour
    },
}
