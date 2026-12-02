from celery import Celery
from celery.signals import worker_ready, worker_shutdown

from app.config import settings

# Create Celery application
celery_app = Celery(
    "codesentinel",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.workers.review_tasks",
    ],
)

# Configure Celery
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minutes
    task_soft_time_limit=25 * 60,  # 25 minutes
    worker_max_tasks_per_child=100,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    worker_concurrency=4,
    broker_connection_retry_on_startup=True,
)

# Task routes
celery_app.conf.task_routes = {
    "app.workers.review_tasks.process_review_job": {"queue": "reviews"},
    "app.workers.review_tasks.retry_failed_jobs": {"queue": "reviews"},
    "app.workers.review_tasks.dispatch_pending_jobs": {"queue": "reviews"},
    "app.workers.review_tasks.cleanup_old_jobs": {"queue": "reviews"},
}

# Periodic schedules (requires `celery -A app.workers.celery_app worker --beat`)
celery_app.conf.beat_schedule = {
    "dispatch-pending-jobs": {
        "task": "app.workers.review_tasks.dispatch_pending_jobs",
        "schedule": 60.0,  # every minute
    },
    "retry-failed-jobs": {
        "task": "app.workers.review_tasks.retry_failed_jobs",
        "schedule": 300.0,  # every 5 minutes
    },
    "cleanup-old-jobs": {
        "task": "app.workers.review_tasks.cleanup_old_jobs",
        "schedule": 86400.0,  # daily
    },
}


@worker_ready.connect
def worker_ready_handler(sender, **kwargs):
    """Handler for when worker is ready."""
    print(f"✅ Worker {sender} is ready")


@worker_shutdown.connect
def worker_shutdown_handler(sender, **kwargs):
    """Handler for when worker is shutting down."""
    print(f"🛑 Worker {sender} is shutting down")


if __name__ == "__main__":
    celery_app.start()