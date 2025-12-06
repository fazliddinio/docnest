"""Unit tests for retry utilities."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.retry import retry_async, retry_sync


@pytest.mark.asyncio
async def test_retry_async_success_first_try():
    """Test retry succeeds on first attempt."""
    func = AsyncMock(return_value="success")
    
    result = await retry_async(func, max_retries=3)
    
    assert result == "success"
    assert func.call_count == 1


@pytest.mark.asyncio
async def test_retry_async_succeeds_after_failures():
    """Test retry succeeds after some failures."""
    func = AsyncMock(side_effect=[Exception("fail"), Exception("fail"), "success"])
    
    result = await retry_async(func, max_retries=3, initial_delay=0.01)
    
    assert result == "success"
    assert func.call_count == 3


@pytest.mark.asyncio
async def test_retry_async_exhausts_retries():
    """Test retry raises after exhausting retries."""
    func = AsyncMock(side_effect=Exception("always fails"))
    
    with pytest.raises(Exception, match="always fails"):
        await retry_async(func, max_retries=2, initial_delay=0.01)
    
    assert func.call_count == 3  # Initial + 2 retries


@pytest.mark.asyncio
async def test_retry_async_custom_exceptions():
    """Test retry only catches specified exceptions."""
    class CustomError(Exception):
        pass
    
    func = AsyncMock(side_effect=ValueError("different error"))
    
    with pytest.raises(ValueError):
        await retry_async(func, max_retries=1, exceptions=(CustomError,), initial_delay=0.01)


@pytest.mark.asyncio
async def test_retry_async_exponential_backoff():
    """Test retry uses exponential backoff."""
    func = AsyncMock(side_effect=[Exception("fail"), "success"])
    
    with patch("asyncio.sleep") as mock_sleep:
            await retry_async(func, max_retries=1, initial_delay=0.01)
        
        # Should have slept once
        assert mock_sleep.call_count == 1


def test_retry_sync_success():
    """Test sync retry succeeds."""
    func = MagicMock(return_value="success")
    
    result = retry_sync(func, max_retries=3)
    
    assert result == "success"
    assert func.call_count == 1


def test_retry_sync_exhausts_retries():
    """Test sync retry exhausts retries."""
    func = MagicMock(side_effect=Exception("always fails"))
    
    with pytest.raises(Exception):
        retry_sync(func, max_retries=2, initial_delay=0.01)
    
    assert func.call_count == 3

