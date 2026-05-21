"""Retry policies and timeouts for external dependencies."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import TypeVar

from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

from app.core.config import settings

T = TypeVar("T")

RETRYABLE = (
    ConnectionError,
    TimeoutError,
    OSError,
)


def _before_sleep(retry_state: RetryCallState) -> None:
    from app.core.logging import get_logger

    exc = retry_state.outcome.exception() if retry_state.outcome else None
    get_logger("resilience").warning(
        "retrying_external_call",
        attempt=retry_state.attempt_number,
        fn=str(retry_state.fn),
        error_type=type(exc).__name__ if exc else None,
    )


def with_retry(
    *,
    attempts: int | None = None,
    min_wait: float | None = None,
    max_wait: float | None = None,
    retry_on: tuple[type[BaseException], ...] = RETRYABLE,
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Decorator: exponential backoff + jitter via tenacity."""
    return retry(
        reraise=True,
        stop=stop_after_attempt(attempts or settings.retry_max_attempts),
        wait=wait_random_exponential(
            multiplier=min_wait or settings.retry_min_wait_seconds,
            max=max_wait or settings.retry_max_wait_seconds,
        ),
        retry=retry_if_exception_type(retry_on),
        before_sleep=_before_sleep,
    )


def jittered_backoff(attempt: int, *, base: float = 1.0, cap: float = 60.0) -> float:
    """Celery-style backoff seconds with full jitter."""
    exp = min(cap, base * (2 ** attempt))
    return random.uniform(0, exp)
