"""Unit tests for RAG service."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.services.rag import RAGService, RAGAnswer
from app.services.search import SearchResultItem


@pytest.mark.asyncio
async def test_rag_service_build_context():
    """Test context building from search results."""
    service = RAGService()
    
    sources = [
        SearchResultItem(
            chunk_id=uuid4(),
            doc_id=uuid4(),
            score=0.9,
            text="Test content 1",
            page_number=1,
            section_heading=None,
            is_table=False,
            document_filename="test.pdf",
            document_category=None,
        ),
        SearchResultItem(
            chunk_id=uuid4(),
            doc_id=uuid4(),
            score=0.8,
            text="Test content 2",
            page_number=2,
            section_heading="Section",
            is_table=False,
            document_filename="test.pdf",
            document_category=None,
        ),
    ]
    
    context = service._build_context(sources, max_tokens=1000)
    
    assert "[Source 1" in context
    assert "[Source 2" in context
    assert "Test content 1" in context
    assert "Test content 2" in context


def test_rag_service_build_prompt():
    """Test prompt building."""
    service = RAGService()
    
    question = "What is this about?"
    context = "Context from documents..."
    
    prompt = service._build_prompt(question, context)
    
    assert question in prompt
    assert context in prompt
    assert "Answer based ONLY" in prompt


@pytest.mark.asyncio
async def test_rag_service_answer_with_sources():
    """Test RAG answer generation with sources."""
    service = RAGService()
    
    with patch("app.services.rag.search_service") as mock_search:
        with patch.object(service, "client") as mock_client:
            # Mock search results
            mock_search.hybrid_search = AsyncMock(return_value=[
                SearchResultItem(
                    chunk_id=uuid4(),
                    doc_id=uuid4(),
                    score=2.0,
                    text="Test content",
                    page_number=1,
                    section_heading=None,
                    is_table=False,
                    document_filename="test.pdf",
                    document_category=None,
                ),
            ])
            
            # Mock OpenAI response
            mock_response = MagicMock()
            mock_response.choices = [MagicMock(message=MagicMock(content="Test answer"))]
            mock_response.usage = MagicMock(prompt_tokens=100, completion_tokens=50)
            mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
            
            result = await service.answer(
                question="Test question",
                org_id=uuid4(),
                db=MagicMock(),
                max_context_chunks=5,
            )
            
            assert isinstance(result, RAGAnswer)
            assert result.answer == "Test answer"
            assert len(result.sources) > 0


@pytest.mark.asyncio
async def test_rag_service_answer_no_sources():
    """Test RAG answer when no sources found."""
    service = RAGService()
    
    with patch("app.services.rag.search_service") as mock_search:
        mock_search.hybrid_search = AsyncMock(return_value=[])
        
        result = await service.answer(
            question="Test question",
            org_id=uuid4(),
            db=MagicMock(),
        )
        
        assert isinstance(result, RAGAnswer)
        assert "don't have information" in result.answer.lower() or "couldn't find" in result.answer.lower()
        assert len(result.sources) == 0

