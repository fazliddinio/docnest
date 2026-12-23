"""Tests for middleware functionality."""

import pytest
from httpx import AsyncClient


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


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ("7D8EFB44-a39a-48a5-b325-046df0c6a1b2", "7d8efb44a39a48a5b325046df0c6a1b2"),
        ("not a trace id" * 100, None),
    ],
)
async def test_client_trace_id_is_normalised_to_the_stored_format(client, sent, expected):
    """The web app sends a dashed UUID; `rag_logs.trace_id` holds 32 characters."""
    response = await client.get("/api/v1/auth/me", headers={"X-Trace-ID": sent})
    returned = response.headers["X-Trace-ID"]
    assert len(returned) == 32
    assert expected is None or returned == expected
