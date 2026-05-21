"""Unit tests for rate limiting service."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException, status

from app.services.rate_limit import RateLimiter, check_rate_limit, RATE_LIMITS


@pytest.mark.asyncio
async def test_rate_limiter_allows_requests():
    """Test rate limiter allows requests within limit."""
    limiter = RateLimiter()
    
    with patch("app.services.rate_limit.redis") as mock_redis:
        mock_client = AsyncMock()
        mock_redis.from_url.return_value = mock_client
        
        # Mock pipeline execution
        mock_pipe = AsyncMock()
        mock_client.pipeline.return_value = mock_pipe
        mock_pipe.execute = AsyncMock(return_value=[None, 5, None, None])  # count=5
        
        result = await limiter.check("test-key", max_requests=10, window_seconds=60)
        
        assert result.allowed is True
        assert result.remaining >= 0


@pytest.mark.asyncio
async def test_rate_limiter_blocks_exceeding_requests():
    """Test rate limiter blocks requests exceeding limit."""
    limiter = RateLimiter()
    
    with patch("app.services.rate_limit.redis") as mock_redis:
        mock_client = AsyncMock()
        mock_redis.from_url.return_value = mock_client
        
        mock_pipe = AsyncMock()
        mock_client.pipeline.return_value = mock_pipe
        mock_pipe.execute = AsyncMock(return_value=[None, 15, None, None])  # count=15
        
        result = await limiter.check("test-key", max_requests=10, window_seconds=60)
        
        assert result.allowed is False


@pytest.mark.asyncio
async def test_check_rate_limit_allows():
    """Test check_rate_limit allows within limit."""
    with patch("app.services.rate_limit.rate_limiter") as mock_limiter:
        mock_limiter.check = AsyncMock(return_value=MagicMock(
            allowed=True,
            remaining=5,
            reset_at=1000.0,
        ))
        
        result = await check_rate_limit("test-key", "api_global", "free")
        
        assert result.allowed is True


@pytest.mark.asyncio
async def test_check_rate_limit_raises_on_exceed():
    """Test check_rate_limit raises exception when exceeded."""
    with patch("app.services.rate_limit.rate_limiter") as mock_limiter:
        mock_limiter.check = AsyncMock(return_value=MagicMock(
            allowed=False,
            remaining=0,
            reset_at=1000.0,
        ))
        
        with pytest.raises(HTTPException) as exc_info:
            await check_rate_limit("test-key", "api_global", "free")
        
        assert exc_info.value.status_code == status.HTTP_429_TOO_MANY_REQUESTS


def test_rate_limits_configuration():
    """Test rate limits are properly configured."""
    assert "free" in RATE_LIMITS
    assert "enterprise" in RATE_LIMITS
    assert "api_global" in RATE_LIMITS["free"]
    assert "search" in RATE_LIMITS["free"]
    assert "rag" in RATE_LIMITS["free"]
    assert "upload" in RATE_LIMITS["free"]

