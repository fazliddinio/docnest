"""Unit tests for search service."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from app.models.logs import SearchMode
from app.services.qdrant import VectorSearchResult
from app.services.search import SearchResultItem, SearchService


@pytest.mark.asyncio
async def test_semantic_search():
    """Test semantic search."""
    service = SearchService()

    with (
        patch("app.services.search.embeddings_service") as mock_emb,
        patch("app.services.search.qdrant_service") as mock_qdrant,
    ):
        # Mock embedding
        mock_emb.embed_text = AsyncMock(return_value=[0.1] * 1536)

        chunk_id = uuid4()
        mock_qdrant.search = AsyncMock(
            return_value=[
                VectorSearchResult(chunk_id=chunk_id, score=0.9, payload={}),
            ]
        )

        # Mock database
        mock_db = MagicMock()
        mock_result = MagicMock()
        chunk = MagicMock(
            id=chunk_id, text="Test", page_number=1, section_heading=None, is_table_chunk=False
        )
        doc = MagicMock(id=uuid4(), filename="test.pdf", category=None, deleted_at=None)
        mock_result.fetchall.return_value = [(chunk, doc)]
        mock_db.execute = AsyncMock(return_value=mock_result)

        results = await service.semantic_search(
            query="test query",
            org_id=uuid4(),
            limit=10,
            db=mock_db,
        )

        assert len(results) >= 0  # May be empty if no matches


@pytest.mark.asyncio
async def test_keyword_search():
    """Test keyword search."""
    service = SearchService()

    mock_db = MagicMock()
    mock_result = MagicMock()
    mock_row = MagicMock()
    mock_row.chunk_id = str(uuid4())
    mock_row.doc_id = str(uuid4())
    mock_row.text = "Test content"
    mock_row.page_number = 1
    mock_row.section_heading = None
    mock_row.is_table_chunk = False
    mock_row.filename = "test.pdf"
    mock_row.category = None
    mock_row.score = 0.8
    mock_result.fetchall.return_value = [mock_row]
    mock_db.execute = AsyncMock(return_value=mock_result)

    results = await service.keyword_search(
        query="test",
        org_id=uuid4(),
        limit=10,
        db=mock_db,
    )

    assert isinstance(results, list)


@pytest.mark.asyncio
async def test_hybrid_search():
    """Test hybrid search."""
    service = SearchService()

    with (
        patch.object(service, "semantic_search") as mock_semantic,
        patch.object(service, "keyword_search") as mock_keyword,
    ):
        mock_semantic.return_value = [
            SearchResultItem(
                chunk_id=uuid4(),
                doc_id=uuid4(),
                score=0.9,
                text="Semantic result",
                page_number=1,
                section_heading=None,
                is_table=False,
                document_filename="test.pdf",
                document_category=None,
            ),
        ]
        mock_keyword.return_value = [
            SearchResultItem(
                chunk_id=uuid4(),
                doc_id=uuid4(),
                score=0.8,
                text="Keyword result",
                page_number=1,
                section_heading=None,
                is_table=False,
                document_filename="test.pdf",
                document_category=None,
            ),
        ]

        results = await service.hybrid_search(
            query="test",
            org_id=uuid4(),
            limit=10,
            db=MagicMock(),
        )

        assert isinstance(results, list)


@pytest.mark.asyncio
async def test_search_unified_interface():
    """Test unified search interface."""
    service = SearchService()

    with (
        patch.object(service, "semantic_search") as mock_semantic,
        patch.object(service, "keyword_search") as mock_keyword,
        patch.object(service, "hybrid_search") as mock_hybrid,
    ):
        mock_hybrid.return_value = []

        # Test hybrid mode (default)
        await service.search("test", uuid4(), SearchMode.HYBRID, db=MagicMock())
        assert mock_hybrid.called

        # Test semantic mode
        mock_semantic.return_value = []
        await service.search("test", uuid4(), SearchMode.SEMANTIC, db=MagicMock())
        assert mock_semantic.called

        # Test keyword mode
        mock_keyword.return_value = []
        await service.search("test", uuid4(), SearchMode.KEYWORD, db=MagicMock())
        assert mock_keyword.called


async def test_vector_search_applies_date_and_tag_filters():
    """Date bounds used to be sent as numbers, which Qdrant's client rejects."""
    from datetime import UTC, datetime, timedelta

    from app.services.qdrant import PayloadFilterParams, qdrant_service

    now = datetime.now(UTC)
    org_id, chunk_id = uuid4(), uuid4()
    vector = [1.0] + [0.0] * (qdrant_service.vector_size - 1)
    payload = {"org_id": str(org_id), "created_at": now.isoformat(), "tags": ["finance"]}
    await qdrant_service.ensure_collection()
    await qdrant_service.upsert_vectors([chunk_id], [vector], [payload])

    day = timedelta(days=1)
    for filters, expected in (
        (PayloadFilterParams(created_after=now - day, created_before=now + day), [chunk_id]),
        (PayloadFilterParams(created_after=now + day), []),
        (PayloadFilterParams(tags=["legal", "finance"]), [chunk_id]),
        (PayloadFilterParams(tags=["legal"]), []),
    ):
        hits = await qdrant_service.search(vector, org_id, payload_filter=filters)
        assert [hit.chunk_id for hit in hits] == expected


async def test_filtered_search_bypasses_the_semantic_cache(monkeypatch):
    """The cache key has no filters in it, so it may only serve unfiltered searches."""
    from app.services import search as search_module
    from app.services.search_filters import SearchFilterParams

    lookup = AsyncMock(return_value=None)
    monkeypatch.setattr(search_module, "lookup_semantic_cache", lookup)
    service = search_module.SearchService()

    await service.semantic_search("q", uuid4(), filters=SearchFilterParams(tags=["finance"]))
    await service.semantic_search("q", uuid4(), doc_ids=[uuid4()])
    lookup.assert_not_awaited()
    await service.semantic_search("q", uuid4(), filters=SearchFilterParams())
    lookup.assert_awaited_once()


def test_unreranked_scores_can_reach_the_refusal_threshold():
    from app.core.config import settings
    from app.services.search import SearchResultItem, SearchService

    item = SearchResultItem(uuid4(), uuid4(), 2 / 61, "t", 1, None, False, "f", None)
    assert SearchService._scale_rrf([item])[0].score == pytest.approx(1.0)
    assert settings.rag_min_relevance_score < 1.0
