"""Circuit breaker pattern for external service calls."""

import asyncio
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Any
import structlog

logger = structlog.get_logger()


class CircuitState(str, Enum):
    """Circuit breaker states."""
    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker."""
    failure_threshold: int = 5  # Open circuit after N failures
    success_threshold: int = 2  # Close circuit after N successes
    timeout: float = 60.0  # Time to wait before trying half-open
    expected_exception: type[Exception] = Exception


class CircuitBreaker:
    """Circuit breaker for protecting external service calls."""
    
    def __init__(
        self,
        name: str,
        config: CircuitBreakerConfig | None = None,
    ):
        """Initialize circuit breaker.
        
        Args:
            name: Name of the circuit breaker.
            config: Configuration options.
        """
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: float | None = None
        self._lock = asyncio.Lock()
    
    async def call(
        self,
        func: Callable[..., Any],
        *args,
        **kwargs,
    ) -> Any:
        """Call a function with circuit breaker protection.
        
        Args:
            func: The function to call.
            *args: Positional arguments.
            **kwargs: Keyword arguments.
            
        Returns:
            Result of the function call.
            
        Raises:
            Exception: If circuit is open or function fails.
        """
        async with self._lock:
            # Check if we should transition to half-open
            if self.state == CircuitState.OPEN:
                if self.last_failure_time:
                    elapsed = time.time() - self.last_failure_time
                    if elapsed >= self.config.timeout:
                        logger.info(
                            "Circuit breaker transitioning to half-open",
                            circuit=self.name,
                        )
                        self.state = CircuitState.HALF_OPEN
                        self.success_count = 0
                    else:
                        raise Exception(
                            f"Circuit breaker {self.name} is OPEN. "
                            f"Retry after {int(self.config.timeout - elapsed)}s"
                        )
                else:
                    raise Exception(f"Circuit breaker {self.name} is OPEN")
        
        # Try to call the function
        try:
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            else:
                result = func(*args, **kwargs)
            
            # Success - update state
            async with self._lock:
                await self._on_success()
            
            return result
            
        except self.config.expected_exception as e:
            async with self._lock:
                await self._on_failure()
            raise
    
    async def _on_success(self):
        """Handle successful call."""
        if self.state == CircuitState.HALF_OPEN:
            self.success_count += 1
            if self.success_count >= self.config.success_threshold:
                logger.info(
                    "Circuit breaker closing",
                    circuit=self.name,
                )
                self.state = CircuitState.CLOSED
                self.failure_count = 0
                self.success_count = 0
        elif self.state == CircuitState.CLOSED:
            # Reset failure count on success
            self.failure_count = 0
    
    async def _on_failure(self):
        """Handle failed call."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.state == CircuitState.HALF_OPEN:
            # Failed in half-open, go back to open
            logger.warning(
                "Circuit breaker reopening after half-open failure",
                circuit=self.name,
            )
            self.state = CircuitState.OPEN
            self.success_count = 0
        elif self.state == CircuitState.CLOSED:
            if self.failure_count >= self.config.failure_threshold:
                logger.error(
                    "Circuit breaker opening",
                    circuit=self.name,
                    failures=self.failure_count,
                )
                self.state = CircuitState.OPEN
    
    def reset(self):
        """Manually reset the circuit breaker."""
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time = None


# Global circuit breakers for external services
openai_circuit_breaker = CircuitBreaker(
    "openai",
    CircuitBreakerConfig(
        failure_threshold=5,
        success_threshold=2,
        timeout=60.0,
    ),
)

qdrant_circuit_breaker = CircuitBreaker(
    "qdrant",
    CircuitBreakerConfig(
        failure_threshold=5,
        success_threshold=2,
        timeout=30.0,
    ),
)

redis_circuit_breaker = CircuitBreaker(
    "redis",
    CircuitBreakerConfig(
        failure_threshold=5,
        success_threshold=2,
        timeout=30.0,
    ),
)


