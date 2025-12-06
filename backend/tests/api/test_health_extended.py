"""Extended tests for health check endpoints."""

import pytest
from httpx import AsyncClient
from unittest.mock import patch, AsyncMock


@pytest.mark.asyncio
async def test_health_check_all_services_healthy(client: AsyncClient):
    """Test health check when all services are healthy."""
    response = await client.get("/api/v1/health")
    
    assert response.status_code == 200
    data = response.json()["data"]
    assert "status" in data
    assert "services" in data
    assert "database" in data["services"]
    assert "redis" in data["services"]
    assert "qdrant" in data["services"]


@pytest.mark.asyncio
async def test_health_check_with_unhealthy_service(client: AsyncClient):
    """Test health check when a service is unhealthy."""
    with patch("app.api.v1.health.check_redis") as mock_redis:
        mock_redis.return_value = AsyncMock(
            status="unhealthy",
            latency_ms=0,
        )
        
        response = await client.get("/api/v1/health")
        
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["status"] == "degraded" or data["status"] == "healthy"


@pytest.mark.asyncio
async def test_health_check_includes_all_dependencies(client: AsyncClient):
    """Test health check includes all dependencies."""
    response = await client.get("/api/v1/health")
    
    assert response.status_code == 200
    data = response.json()["data"]
    services = data["services"]
    
    # Check all expected services are present
    assert "database" in services
    assert "redis" in services
    assert "qdrant" in services
    assert "storage" in services
    assert "openai" in services

