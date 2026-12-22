"""Fila de tarefas. Celery em produção; threads no desenvolvimento sem Redis."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from celery import Celery
from celery.signals import worker_process_init

from app.core.config import get_settings
from app.core.database import engine
from app.core.logging import configure_logging
from app.services.analysis import execute_analysis
from app.services.review import execute_review

settings = get_settings()
configure_logging()
celery_app = Celery("codesense", broker=settings.redis_url or "memory://")
celery_app.conf.update(
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    worker_prefetch_multiplier=1,
    task_time_limit=settings.analysis_timeout + settings.clone_timeout + 300,
    broker_connection_retry_on_startup=True,
    # O código analisado é hostil por princípio: recicla o processo de tempos em tempos.
    worker_max_tasks_per_child=20,
    worker_hijack_root_logger=False,
)
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="codesense-task")


@worker_process_init.connect
def _discard_inherited_connections(**_kwargs) -> None:
    engine.dispose(close=False)


@celery_app.task(name="codesense.analyze")
def analyze_task(analysis_id: str) -> None:
    execute_analysis(uuid.UUID(analysis_id))


@celery_app.task(name="codesense.review")
def review_task(review_id: str) -> None:
    execute_review(uuid.UUID(review_id))


def _dispatch(task, function: Callable[[uuid.UUID], None], identifier: uuid.UUID) -> None:
    mode = get_settings().task_mode
    if mode == "celery":
        task.delay(str(identifier))
    elif mode == "thread":
        _pool.submit(function, identifier)
    else:
        function(identifier)


def enqueue_analysis(analysis_id: uuid.UUID) -> None:
    _dispatch(analyze_task, execute_analysis, analysis_id)


def enqueue_review(review_id: uuid.UUID) -> None:
    _dispatch(review_task, execute_review, review_id)
