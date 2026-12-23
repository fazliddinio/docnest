"""Rate limiting as seen by API clients."""

from unittest.mock import AsyncMock, patch

import pytest
from app.core.config import settings
from app.main import app
from httpx import ASGITransport, AsyncClient
from redis.exceptions import ConnectionError as RedisConnectionError


async def test_limit_is_counted_per_user_and_reported(auth_client, test_org, create_user):
    from app.core.security import create_access_token

    url = f"/api/v1/organizations/{test_org.id}/documents"
    files = {"file": ("a.exe", b"x", "application/x-executable")}

    first = await auth_client.post(url, files=files)
    assert first.headers["X-RateLimit-Limit"] == "5"
    assert first.headers["X-RateLimit-Remaining"] == "4"
    for _ in range(4):
        await auth_client.post(url, files=files)

    blocked = await auth_client.post(url, files=files)
    assert blocked.status_code == 429
    assert blocked.headers["content-type"] == "application/problem+json"
    assert int(blocked.headers["Retry-After"]) > 0

    # Same address, different user: a separate budget
    token = create_access_token({"sub": str((await create_user()).id)})
    other = await auth_client.post(url, files=files, headers={"Authorization": f"Bearer {token}"})
    assert other.status_code == 403


async def test_requests_pass_when_redis_is_down(auth_client):
    broken = AsyncMock(side_effect=RedisConnectionError("down"))
    with patch("app.services.rate_limit.rate_limiter.check", broken):
        assert (await auth_client.get("/api/v1/auth/me")).status_code == 200


async def test_a_failing_endpoint_runs_only_once(auth_client, test_org):
    """The limiter used to catch the endpoint's error and run the request again."""
    search = AsyncMock(side_effect=RuntimeError("bug"))
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(
        transport=transport, base_url="http://test", headers=auth_client.headers
    ) as client:
        with patch("app.services.search.search_service.search", search):
            response = await client.post(
                f"/api/v1/organizations/{test_org.id}/search", json={"query": "invoice"}
            )
    assert response.status_code == 500
    assert "bug" not in response.text
    search.assert_awaited_once()


@pytest.mark.parametrize(("trusted", "second_status"), [(False, 429), (True, 401)])
async def test_forwarded_address_counts_only_behind_a_trusted_proxy(
    client, test_org, monkeypatch, trusted, second_status
):
    monkeypatch.setattr(settings, "trust_proxy_headers", trusted)
    url = f"/api/v1/organizations/{test_org.id}/rag/answer"
    for _ in range(10):
        await client.post(
            url, json={"question": "invoice?"}, headers={"X-Forwarded-For": "10.0.0.1"}
        )
    spoofed = await client.post(
        url, json={"question": "invoice?"}, headers={"X-Forwarded-For": "10.0.0.2"}
    )
    assert spoofed.status_code == second_status


async def test_metrics_use_the_route_not_the_raw_path(auth_client, test_org):
    await auth_client.get(f"/api/v1/organizations/{test_org.id}/documents")
    metrics = (await auth_client.get("/metrics")).text
    request_lines = [m for m in metrics.splitlines() if m.startswith("http_requests_total{")]
    assert any("/organizations/{org_id}/documents" in line for line in request_lines)
    assert not any(str(test_org.id) in line for line in request_lines)
