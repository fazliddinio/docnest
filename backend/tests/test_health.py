"""Tests for health check and application endpoints.

Tests cover:
- Health check endpoint
- Root endpoint
- Error handling (RFC 7807 problem details)
"""

from httpx import AsyncClient


class TestHealthCheck:
    """Tests for GET /api/v1/health."""

    async def test_health_check(self, client: AsyncClient):
        """Test health check returns appropriate status."""
        response = await client.get("/api/v1/health")

        assert response.status_code == 200
        data = response.json()
        # Status can be healthy or degraded depending on external services
        assert data["status"] in ["healthy", "degraded"]
        assert "services" in data
        assert "database" in data["services"]


class TestRootEndpoint:
    """Tests for GET /."""

    async def test_root_returns_info(self, client: AsyncClient):
        """Test root endpoint returns app info."""
        response = await client.get("/")

        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "version" in data


class TestErrorHandling:
    """Tests for RFC 7807 error responses."""

    async def test_404_not_found(self, client: AsyncClient):
        """Test 404 for non-existent route."""
        response = await client.get("/api/v1/nonexistent")

        assert response.status_code == 404

    async def test_validation_error_format(self, client: AsyncClient):
        """Test validation error returns application/problem+json."""
        response = await client.post("/api/v1/auth/register", json={})

        assert response.status_code == 422
        assert "application/problem+json" in response.headers["content-type"]
        data = response.json()
        assert data["code"] == "VALIDATION_ERROR"
        assert data["status"] == 422
        assert "errors" in data
        assert "trace_id" in data

    async def test_unauthorized_error_format(self, client: AsyncClient):
        """Test unauthorized error returns application/problem+json."""
        response = await client.get("/api/v1/auth/me")

        assert response.status_code == 401
        assert "application/problem+json" in response.headers["content-type"]
        data = response.json()
        assert data["code"] == "UNAUTHORIZED"
        assert data["status"] == 401
