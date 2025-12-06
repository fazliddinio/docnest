"""Tests for events/SSE endpoints."""

import pytest
from httpx import AsyncClient
from uuid import uuid4

from app.models.organization import Organization
from app.models.user import User


@pytest.mark.asyncio
async def test_stream_events_requires_auth(
    client: AsyncClient,
    test_org: Organization,
):
    """Test SSE endpoint requires authentication."""
    response = await client.get(
        f"/api/v1/organizations/{test_org.id}/events",
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_stream_events_requires_membership(
    client: AsyncClient,
    test_user: User,
    auth_headers: dict,
):
    """Test SSE endpoint requires organization membership."""
    random_org_id = uuid4()
    response = await client.get(
        f"/api/v1/organizations/{random_org_id}/events",
        headers=auth_headers,
    )
    assert response.status_code in [403, 404]


@pytest.mark.asyncio
async def test_stream_events_success(
    auth_client: AsyncClient,
    test_org: Organization,
):
    """Test SSE endpoint streams events."""
    response = await auth_client.get(
        f"/api/v1/organizations/{test_org.id}/events",
    )
    # SSE endpoint should return 200 with event-stream content type
    assert response.status_code == 200
    assert "text/event-stream" in response.headers.get("content-type", "")

