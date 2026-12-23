"""Tests for search and RAG API endpoints.

Tests cover:
- Document search (semantic, keyword, hybrid modes)
- RAG question answering
- Search logging
- RAG logging
"""

import json
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient


class TestDocumentSearch:
    """Tests for POST /api/v1/organizations/{org_id}/search."""

    async def test_search_empty_results(
        self, auth_client: AsyncClient, test_org, mock_embeddings_service, mock_qdrant_service
    ):
        """Test semantic search with no matching results."""
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/search",
            json={"query": "nonexistent content", "mode": "semantic"},
        )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["results"] == []
        assert data["search_mode"] == "semantic"

    async def test_search_semantic_mode(
        self, auth_client: AsyncClient, test_org, mock_embeddings_service, mock_qdrant_service
    ):
        """Test semantic search mode."""
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/search",
            json={"query": "test query", "mode": "semantic"},
        )

        assert response.status_code == 200
        assert response.json()["data"]["search_mode"] == "semantic"

    async def test_search_keyword_mode(self, auth_client: AsyncClient, test_org):
        """Test keyword search mode (requires PostgreSQL)."""
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/search",
            json={"query": "test query", "mode": "keyword"},
        )

        assert response.status_code == 200
        assert response.json()["data"]["search_mode"] == "keyword"

    async def test_search_with_limit(
        self, auth_client: AsyncClient, test_org, mock_embeddings_service, mock_qdrant_service
    ):
        """Test semantic search with custom limit."""
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/search",
            json={"query": "test", "mode": "semantic", "limit": 5},
        )

        assert response.status_code == 200

    async def test_search_with_doc_filter(
        self,
        auth_client: AsyncClient,
        test_org,
        test_document,
        mock_embeddings_service,
        mock_qdrant_service,
    ):
        """Test semantic search filtered to specific document."""
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/search",
            json={
                "query": "test",
                "mode": "semantic",
                "filters": {"doc_ids": [str(test_document.id)]},
            },
        )

        assert response.status_code == 200

    async def test_search_requires_auth(self, client: AsyncClient, test_org):
        """Test search requires authentication."""
        response = await client.post(
            f"/api/v1/organizations/{test_org.id}/search",
            json={"query": "test", "mode": "semantic"},
        )

        assert response.status_code == 401

    async def test_search_records_latency(
        self, auth_client: AsyncClient, test_org, mock_embeddings_service, mock_qdrant_service
    ):
        """Test search response includes latency."""
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/search",
            json={"query": "test", "mode": "semantic"},
        )

        assert response.status_code == 200
        assert "latency_ms" in response.json()["data"]


class TestRAGAnswer:
    """Tests for POST /api/v1/organizations/{org_id}/rag/answer."""

    async def test_rag_answer_success(
        self,
        auth_client: AsyncClient,
        test_org,
        mock_embeddings_service,
        mock_qdrant_service,
        mock_openai,
    ):
        """Test RAG answer generation."""
        with patch("app.services.rag.rag_service") as mock_rag:
            from dataclasses import dataclass
            from uuid import uuid4

            @dataclass
            class MockSource:
                chunk_id: str = None
                doc_id: str = None
                document_filename: str = "test.pdf"
                page_number: int = 1
                section_heading: str = "Section"
                text: str = "Source text"
                score: float = 0.9

                def __post_init__(self):
                    if self.chunk_id is None:
                        self.chunk_id = str(uuid4())
                    if self.doc_id is None:
                        self.doc_id = str(uuid4())

            @dataclass
            class MockAnswer:
                answer: str = "This is the AI answer."
                sources: list = None
                chunks_retrieved: int = 5
                chunks_used: int = 3
                model: str = "gpt-4"
                tokens_in: int = 100
                tokens_out: int = 50
                trace_id: str = "trace-1"

                def __post_init__(self):
                    if self.sources is None:
                        self.sources = [MockSource()]

            mock_rag.answer = AsyncMock(return_value=MockAnswer())

            response = await auth_client.post(
                f"/api/v1/organizations/{test_org.id}/rag/answer",
                json={"question": "What is the document about?"},
            )

            assert response.status_code == 200
            data = response.json()["data"]
            assert "answer" in data
            assert "citations" in data
            assert "metadata" in data

    async def test_rag_requires_auth(self, client: AsyncClient, test_org):
        """Test RAG requires authentication."""
        response = await client.post(
            f"/api/v1/organizations/{test_org.id}/rag/answer",
            json={"question": "Test question?"},
        )

        assert response.status_code == 401

    async def test_rag_empty_question(self, auth_client: AsyncClient, test_org):
        """Test RAG fails with empty question."""
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/rag/answer",
            json={"question": ""},
        )

        assert response.status_code == 422

    async def test_rag_with_config(
        self,
        auth_client: AsyncClient,
        test_org,
        mock_embeddings_service,
        mock_qdrant_service,
        mock_openai,
    ):
        """Test RAG with custom config options."""
        with patch("app.services.rag.rag_service") as mock_rag:
            from dataclasses import dataclass

            @dataclass
            class MockAnswer:
                answer: str = "Answer"
                sources: list = None
                chunks_retrieved: int = 5
                chunks_used: int = 3
                model: str = "gpt-4"
                tokens_in: int = 100
                tokens_out: int = 50
                trace_id: str = "trace-1"

                def __post_init__(self):
                    self.sources = self.sources or []

            mock_rag.answer = AsyncMock(return_value=MockAnswer())

            response = await auth_client.post(
                f"/api/v1/organizations/{test_org.id}/rag/answer",
                json={
                    "question": "Test?",
                    "config": {
                        "max_context_chunks": 3,
                        "max_tokens": 256,
                        "temperature": 0.5,
                    },
                },
            )

            assert response.status_code == 200


class TestStreamedAnswer:
    """Tests for POST /api/v1/organizations/{org_id}/rag/answer/stream, which the web app uses."""

    async def test_streamed_answers_count_towards_usage(self, auth_client: AsyncClient, test_org):
        async def answer_stream(**_):
            yield {"type": "token", "content": "Eighteen days."}
            yield {
                "type": "done",
                "answer": "Eighteen days.",
                "citations": [],
                "sources": [],
                "model": "no model",
                "tokens_in": None,
                "tokens_out": None,
                "trace_id": None,
            }

        with patch("app.services.rag.rag_service") as mock_rag:
            mock_rag.answer_stream = answer_stream
            response = await auth_client.post(
                f"/api/v1/organizations/{test_org.id}/rag/answer/stream",
                json={"question": "How many PTO days do I get?"},
            )

        events = [json.loads(line[6:]) for line in response.text.splitlines() if line]
        assert [event["type"] for event in events] == ["token", "done", "latency_ms"]

        usage = await auth_client.get(f"/api/v1/organizations/{test_org.id}/usage/current")
        assert usage.json()["data"]["usage"]["rag_queries"]["current"] == 1
