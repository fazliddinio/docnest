"""Unit tests for embeddings service."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from app.core.config import settings
from app.services.embeddings import EmbeddingsService, hashed_bow_vector


@pytest.fixture(autouse=True)
def openai_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests cover the API-backed path; the suite defaults to local embeddings."""
    monkeypatch.setattr(settings, "embedding_provider", "openai")


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_local_vectors_are_closer_for_texts_that_share_words():
    query = hashed_bow_vector("What is the refund policy?", 1024)
    related = hashed_bow_vector("The refund policy allows returns within 30 days.", 1024)
    unrelated = hashed_bow_vector("Kubernetes probes restart failed containers.", 1024)

    assert _cosine(query, related) > _cosine(query, unrelated) + 0.2
    assert query == hashed_bow_vector("What is the refund policy?", 1024)
    assert _cosine(query, query) == pytest.approx(1.0)


def test_local_vector_of_text_without_words_is_not_zero():
    assert any(hashed_bow_vector("?!", 16))


@pytest.mark.asyncio
async def test_embed_text():
    """Test single text embedding."""
    service = EmbeddingsService()

    with (
        patch.object(service, "_get_cached") as mock_cache,
        patch.object(service, "client") as mock_client,
    ):
        # Test cache hit
        mock_cache.return_value = [0.1] * 1536
        result = await service.embed_text("test text")
        assert len(result) == 1536
        mock_client.embeddings.create.assert_not_called()

        # Test cache miss
        mock_cache.return_value = None
        mock_response = MagicMock()
        mock_response.data = [MagicMock(embedding=[0.2] * 1536)]
        mock_response.usage = MagicMock(total_tokens=12)
        mock_client.embeddings.create = AsyncMock(return_value=mock_response)

        with patch.object(service, "_set_cached") as mock_set:
            result = await service.embed_text("new text")
            assert len(result) == 1536
            assert mock_client.embeddings.create.called
            assert mock_set.called


@pytest.mark.asyncio
async def test_embed_texts_batch():
    """Test batch text embedding."""
    service = EmbeddingsService()

    with (
        patch.object(service, "_get_cached_many") as mock_cache_many,
        patch.object(service, "client") as mock_client,
    ):
        mock_cache_many.return_value = [
            [0.1] * 1536,
            None,
            [0.3] * 1536,
        ]

        mock_response = MagicMock()
        mock_response.data = [MagicMock(embedding=[0.2] * 1536)]
        mock_response.usage = MagicMock(total_tokens=12)
        mock_client.embeddings.create = AsyncMock(return_value=mock_response)

        with patch.object(service, "_set_cached"):
            results = await service.embed_texts(["text1", "text2", "text3"])

            assert len(results) == 3
            assert all(len(r) == 1536 for r in results)


@pytest.mark.asyncio
async def test_embed_texts_empty():
    """Test embedding empty list."""
    service = EmbeddingsService()

    results = await service.embed_texts([])
    assert results == []


@pytest.mark.asyncio
async def test_cache_key_generation():
    """Test cache key generation."""
    service = EmbeddingsService()

    key1 = service._get_cache_key("test text")
    key2 = service._get_cache_key("test text")
    key3 = service._get_cache_key("different text")

    assert key1 == key2  # Same text = same key
    assert key1 != key3  # Different text = different key
