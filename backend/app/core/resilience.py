"""Retry policies and timeouts for external dependencies."""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, TypeVar

from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

from app.core.config import settings

if TYPE_CHECKING:
    from collections.abc import Callable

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


def is_transient(exc: BaseException) -> bool:
    """True when retrying could help: network trouble, timeouts, rate limits, 5xx."""
    import httpx
    import openai
    from botocore.exceptions import BotoCoreError, ClientError
    from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
    from redis.exceptions import ConnectionError as RedisConnectionError
    from redis.exceptions import TimeoutError as RedisTimeoutError
    from sqlalchemy.exc import InterfaceError, OperationalError

    if isinstance(exc, FileNotFoundError | PermissionError):
        return False
    if isinstance(exc, ClientError):
        return int(exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)) >= 500
    if isinstance(exc, UnexpectedResponse):
        return (exc.status_code or 0) >= 500 or exc.status_code == 429
    return isinstance(
        exc,
        (
            *RETRYABLE,
            httpx.TransportError,
            openai.APIConnectionError,
            openai.RateLimitError,
            openai.InternalServerError,
            BotoCoreError,
            ResponseHandlingException,
            RedisConnectionError,
            RedisTimeoutError,
            OperationalError,
            InterfaceError,
        ),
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
    exp = min(cap, base * (2**attempt))
    return random.uniform(0, exp)
