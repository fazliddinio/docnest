"""API-level cross-tenant isolation tests."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from httpx import AsyncClient

from app.core.security import create_access_token
from app.models.document import DocumentChunk


@pytest.mark.asyncio
async def test_non_member_cannot_search_org(
    client: AsyncClient,
    test_org,
    create_user,
):
    """User with no membership must not query another org's search endpoint."""
    outsider = await create_user()
    token = create_access_token(data={"sub": str(outsider.id)})

    response = await client.post(
        f"/api/v1/organizations/{test_org.id}/search",
        json={"query": "secret data", "mode": "semantic"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_search_with_foreign_doc_filter_does_not_leak_chunks(
    auth_client: AsyncClient,
    test_org,
    test_db,
    create_org,
    create_user,
    create_document,
    mock_embeddings_service,
):
    """Doc IDs from another org must be stripped before retrieval."""
    other_user = await create_user(email="other@example.com")
    other_org = await create_org(name="Other", owner=other_user)
    foreign_doc = await create_document(org=other_org, user=other_user, filename="secret.pdf")

    foreign_chunk_id = uuid4()

    with patch("app.services.search.qdrant_service") as mock_qdrant:
        mock_qdrant.search = MagicMock(
            return_value=[
                MagicMock(chunk_id=foreign_chunk_id, score=0.99, payload={}),
            ]
        )

        # Seed a chunk for foreign doc so DB hydrate would succeed without org filter
        chunk = DocumentChunk(
            id=foreign_chunk_id,
            doc_id=foreign_doc.id,
            org_id=other_org.id,
            chunk_index=0,
            text="TOP SECRET FROM ORG B",
            text_tokens=5,
            embedding_model="test-model",
        )
        test_db.add(chunk)
        await test_db.commit()

        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/search",
            json={
                "query": "secret",
                "mode": "semantic",
                "filters": {"doc_ids": [str(foreign_doc.id), str(uuid4())]},
            },
        )

    assert response.status_code == 200
    texts = [r.get("text") or "" for r in response.json()["data"]["results"]]
    assert all("TOP SECRET FROM ORG B" not in t for t in texts)

    # Foreign doc_id must be stripped before Qdrant search
    assert mock_qdrant.search.called
    call_kwargs = mock_qdrant.search.call_args.kwargs
    assert call_kwargs.get("doc_ids") in (None, [])
