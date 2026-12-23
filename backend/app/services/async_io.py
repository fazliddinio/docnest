"""Helpers to keep blocking work off the asyncio event loop."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

T = TypeVar("T")


async def run_blocking(func: Callable[..., T], /, *args, **kwargs) -> T:
    """Run a synchronous callable in the default thread pool."""
    return await asyncio.to_thread(func, *args, **kwargs)


_worker_runner: asyncio.Runner | None = None


def run_in_worker_loop(coro: Coroutine[Any, Any, T]) -> T:
    """Run a coroutine from a synchronous Celery task.

    All tasks in a worker process share one event loop. `asyncio.run()` would close
    its loop after each task, while the Redis, Qdrant and OpenAI clients are cached at
    module level and keep connections bound to the loop they were first used on, so
    the second task would fail with "Event loop is closed".

    Needs a pool that runs one task at a time per process (prefork or solo).
    """
    global _worker_runner
    if _worker_runner is None:
        _worker_runner = asyncio.Runner()
    return _worker_runner.run(coro)
