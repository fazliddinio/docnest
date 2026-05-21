"""Critical: semantic search must not hydrate foreign-org chunks."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.qdrant import VectorSearchResult
from app.services.search import search_service
from tests.unit.tenant_isolation_helpers import make_tenant_test_db, seed_two_orgs_with_chunks


@pytest.mark.asyncio
async def test_semantic_search_excludes_foreign_org_chunks():
    factory = await make_tenant_test_db()
    org_a, chunk_a, _org_b, chunk_b = await seed_two_orgs_with_chunks(factory)

    fake_hits = [
        VectorSearchResult(chunk_id=chunk_a.id, score=0.9, payload={}),
        VectorSearchResult(chunk_id=chunk_b.id, score=0.95, payload={}),
    ]

    with patch("app.services.search.embeddings_service") as mock_embed:
        mock_embed.embed_text = AsyncMock(return_value=[0.1] * 8)
        with patch("app.services.search.qdrant_service") as mock_qdrant:
            mock_qdrant.search = MagicMock(return_value=fake_hits)
            async with factory() as db:
                results = await search_service.semantic_search(
                    query="secret",
                    org_id=org_a.id,
                    db=db,
                )

    assert len(results) == 1
    assert results[0].chunk_id == chunk_a.id
    assert "Org A" in results[0].text
    assert all("Org B" not in r.text for r in results)
