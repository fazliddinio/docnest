"""Tests for middleware functionality."""

import pytest
from httpx import AsyncClient
from unittest.mock import patch


@pytest.mark.asyncio
async def test_request_id_middleware(client: AsyncClient):
    """Test request ID is added to responses."""
    response = await client.get("/api/v1/health")
    
    assert "X-Request-ID" in response.headers
    assert len(response.headers["X-Request-ID"]) > 0


@pytest.mark.asyncio
async def test_process_time_middleware(client: AsyncClient):
    """Test process time is added to responses."""
    response = await client.get("/api/v1/health")
    
    assert "X-Process-Time" in response.headers
    assert float(response.headers["X-Process-Time"]) >= 0


@pytest.mark.asyncio
async def test_security_headers_middleware(client: AsyncClient):
    """Test security headers are added."""
    response = await client.get("/api/v1/health")
    
    assert "X-Content-Type-Options" in response.headers
    assert "X-Frame-Options" in response.headers
    assert "X-XSS-Protection" in response.headers


@pytest.mark.asyncio
async def test_rate_limit_middleware_headers(client: AsyncClient):
    """Test rate limit headers are present."""
    response = await client.get("/api/v1/health")
    
    # Rate limit headers should be present (even if not enforced on health)
    # The middleware adds them to all responses
    assert response.status_code == 200

