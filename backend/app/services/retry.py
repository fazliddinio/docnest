"""Retry utilities with exponential backoff."""

import asyncio
import random
from typing import Callable, TypeVar, Any
import structlog

logger = structlog.get_logger()

T = TypeVar("T")


async def retry_async(
    func: Callable[..., Any],
    max_retries: int = 3,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    exceptions: tuple[type[Exception], ...] = (Exception,),
    *args,
    **kwargs,
) -> Any:
    """Retry an async function with exponential backoff.
    
    Args:
        func: The async function to retry.
        max_retries: Maximum number of retry attempts.
        initial_delay: Initial delay in seconds.
        max_delay: Maximum delay in seconds.
        exponential_base: Base for exponential backoff.
        jitter: Add random jitter to delays.
        exceptions: Tuple of exceptions to catch and retry.
        *args: Positional arguments for func.
        **kwargs: Keyword arguments for func.
        
    Returns:
        Result of the function call.
        
    Raises:
        Exception: If all retries are exhausted.
    """
    last_exception = None
    
    for attempt in range(max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except exceptions as e:
            last_exception = e
            
            if attempt == max_retries:
                logger.error(
                    "Retry exhausted",
                    function=func.__name__,
                    attempts=attempt + 1,
                    error=str(e),
                )
                raise
            
            # Calculate delay with exponential backoff
            delay = min(
                initial_delay * (exponential_base ** attempt),
                max_delay,
            )
            
            # Add jitter
            if jitter:
                delay = delay * (0.5 + random.random() * 0.5)
            
            logger.warning(
                "Retrying after failure",
                function=func.__name__,
                attempt=attempt + 1,
                max_retries=max_retries,
                delay=delay,
                error=str(e),
            )
            
            await asyncio.sleep(delay)
    
    # Should never reach here, but just in case
    if last_exception:
        raise last_exception
    raise Exception("Retry failed for unknown reason")


def retry_sync(
    func: Callable[..., Any],
    max_retries: int = 3,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    exceptions: tuple[type[Exception], ...] = (Exception,),
    *args,
    **kwargs,
) -> Any:
    """Retry a sync function with exponential backoff.
    
    Args:
        func: The function to retry.
        max_retries: Maximum number of retry attempts.
        initial_delay: Initial delay in seconds.
        max_delay: Maximum delay in seconds.
        exponential_base: Base for exponential backoff.
        jitter: Add random jitter to delays.
        exceptions: Tuple of exceptions to catch and retry.
        *args: Positional arguments for func.
        **kwargs: Keyword arguments for func.
        
    Returns:
        Result of the function call.
        
    Raises:
        Exception: If all retries are exhausted.
    """
    import time
    
    last_exception = None
    
    for attempt in range(max_retries + 1):
        try:
            return func(*args, **kwargs)
        except exceptions as e:
            last_exception = e
            
            if attempt == max_retries:
                logger.error(
                    "Retry exhausted",
                    function=func.__name__,
                    attempts=attempt + 1,
                    error=str(e),
                )
                raise
            
            # Calculate delay with exponential backoff
            delay = min(
                initial_delay * (exponential_base ** attempt),
                max_delay,
            )
            
            # Add jitter
            if jitter:
                delay = delay * (0.5 + random.random() * 0.5)
            
            logger.warning(
                "Retrying after failure",
                function=func.__name__,
                attempt=attempt + 1,
                max_retries=max_retries,
                delay=delay,
                error=str(e),
            )
            
            time.sleep(delay)
    
    # Should never reach here, but just in case
    if last_exception:
        raise last_exception
    raise Exception("Retry failed for unknown reason")


