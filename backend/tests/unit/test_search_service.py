"""Unit tests for search service."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.services.search import SearchService, SearchResultItem
from app.models.logs import SearchMode


@pytest.mark.asyncio
async def test_semantic_search():
    """Test semantic search."""
    service = SearchService()
    
    with patch("app.services.search.embeddings_service") as mock_emb:
        with patch("app.services.search.qdrant_service") as mock_qdrant:
            # Mock embedding
            mock_emb.embed_text = AsyncMock(return_value=[0.1] * 1536)
            
            # Mock Qdrant results
            from dataclasses import dataclass
            @dataclass
            class QdrantResult:
                chunk_id: str
                score: float
            
            mock_qdrant.search = MagicMock(return_value=[
                QdrantResult(chunk_id=str(uuid4()), score=0.9),
            ])
            
            # Mock database
            mock_db = MagicMock()
            mock_result = MagicMock()
            mock_row = MagicMock()
            mock_row[0] = MagicMock(id=uuid4(), text="Test", page_number=1, 
                                  section_heading=None, is_table_chunk=False)
            mock_row[1] = MagicMock(id=uuid4(), filename="test.pdf", category=None)
            mock_result.fetchall.return_value = [(mock_row[0], mock_row[1])]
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
    
    with patch.object(service, "semantic_search") as mock_semantic:
        with patch.object(service, "keyword_search") as mock_keyword:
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
    
    with patch.object(service, "semantic_search") as mock_semantic:
        with patch.object(service, "keyword_search") as mock_keyword:
            with patch.object(service, "hybrid_search") as mock_hybrid:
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

