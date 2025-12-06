"""Unit tests for circuit breaker service."""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock

from app.services.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitState,
)


@pytest.mark.asyncio
async def test_circuit_breaker_closed_state():
    """Test circuit breaker in closed state allows calls."""
    breaker = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=3))
    
    async def success_func():
        return "success"
    
    result = await breaker.call(success_func)
    assert result == "success"
    assert breaker.state == CircuitState.CLOSED
    assert breaker.failure_count == 0


@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_failures():
    """Test circuit breaker opens after threshold failures."""
    breaker = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=3))
    
    async def failing_func():
        raise Exception("Test error")
    
    # Fail 3 times
    for _ in range(3):
        try:
            await breaker.call(failing_func)
        except Exception:
            pass
    
    assert breaker.state == CircuitState.OPEN
    assert breaker.failure_count >= 3


@pytest.mark.asyncio
async def test_circuit_breaker_rejects_when_open():
    """Test circuit breaker rejects calls when open."""
    breaker = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=2))
    breaker.state = CircuitState.OPEN
    breaker.last_failure_time = asyncio.get_event_loop().time()
    
    async def any_func():
        return "should not execute"
    
    with pytest.raises(Exception, match="Circuit breaker.*is OPEN"):
        await breaker.call(any_func)


@pytest.mark.asyncio
async def test_circuit_breaker_half_open_recovery():
    """Test circuit breaker recovers through half-open state."""
    breaker = CircuitBreaker(
        "test",
        CircuitBreakerConfig(
            failure_threshold=2,
            success_threshold=2,
            timeout=0.1,  # Short timeout for testing
        ),
    )
    breaker.state = CircuitState.OPEN
    breaker.last_failure_time = asyncio.get_event_loop().time() - 0.2  # Past timeout
    
    async def success_func():
        return "success"
    
    # Should transition to half-open and then close after successes
    result = await breaker.call(success_func)
    assert result == "success"
    
    # Second success should close it
    result = await breaker.call(success_func)
    assert result == "success"
    assert breaker.state == CircuitState.CLOSED


@pytest.mark.asyncio
async def test_circuit_breaker_reset():
    """Test manual reset of circuit breaker."""
    breaker = CircuitBreaker("test")
    breaker.state = CircuitState.OPEN
    breaker.failure_count = 5
    
    breaker.reset()
    
    assert breaker.state == CircuitState.CLOSED
    assert breaker.failure_count == 0
    assert breaker.last_failure_time is None


@pytest.mark.asyncio
async def test_circuit_breaker_sync_function():
    """Test circuit breaker works with sync functions."""
    breaker = CircuitBreaker("test")
    
    def sync_func():
        return "sync success"
    
    result = await breaker.call(sync_func)
    assert result == "sync success"


@pytest.mark.asyncio
async def test_circuit_breaker_custom_exception():
    """Test circuit breaker with custom exception type."""
    class CustomError(Exception):
        pass
    
    breaker = CircuitBreaker(
        "test",
        CircuitBreakerConfig(expected_exception=CustomError),
    )
    
    async def raise_custom():
        raise CustomError("Custom error")
    
    with pytest.raises(CustomError):
        await breaker.call(raise_custom)
    
    # Should count as failure
    assert breaker.failure_count > 0

