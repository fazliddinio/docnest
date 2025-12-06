"""Tests for metrics endpoint."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_metrics_endpoint_exists(client: AsyncClient):
    """Test metrics endpoint is accessible."""
    response = await client.get("/metrics")
    
    assert response.status_code == 200
    assert "text/plain" in response.headers.get("content-type", "")
    assert len(response.text) > 0


@pytest.mark.asyncio
async def test_metrics_contains_http_metrics(client: AsyncClient):
    """Test metrics include HTTP request metrics."""
    # Make a request to generate metrics
    await client.get("/api/v1/health")
    
    response = await client.get("/metrics")
    metrics_text = response.text
    
    # Check for Prometheus format
    assert "http_requests_total" in metrics_text or "# HELP" in metrics_text

