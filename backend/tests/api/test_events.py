"""Tests for events/SSE endpoints."""

import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from app.api.v1 import events
from app.models.document import DocStatus, Document
from app.models.organization import Organization
from app.models.user import User
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession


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
    test_document: Document,
    monkeypatch: pytest.MonkeyPatch,
):
    """Test SSE endpoint streams events."""
    document_id = str(test_document.id)
    # The stream never ends by itself and the test transport waits for the whole body,
    # so end it where a client disconnect would: during the wait between two polls.
    monkeypatch.setattr(events.asyncio, "sleep", AsyncMock(side_effect=asyncio.CancelledError))

    response = await auth_client.get(
        f"/api/v1/organizations/{test_org.id}/events",
    )
    # SSE endpoint should return 200 with event-stream content type
    assert response.status_code == 200
    assert "text/event-stream" in response.headers.get("content-type", "")
    assert document_id in response.text


@pytest.mark.asyncio
async def test_stream_reports_a_status_changed_by_the_worker(
    test_engine,
    test_db: AsyncSession,
    test_document: Document,
    monkeypatch: pytest.MonkeyPatch,
):
    """A change committed by another session must reach an already open stream."""
    monkeypatch.setattr(events, "POLL_SECONDS", 0)
    stream = events.document_status_stream(test_document.org_id, None, test_db)
    assert '"status": "indexed"' in await anext(stream)

    async with AsyncSession(test_engine) as worker:
        await worker.execute(update(Document).values(status=DocStatus.FAILED))
        await worker.commit()

    assert '"status": "failed"' in await asyncio.wait_for(anext(stream), timeout=5)
    await stream.aclose()
