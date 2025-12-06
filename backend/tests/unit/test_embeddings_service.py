"""Unit tests for embeddings service."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.embeddings import EmbeddingsService


@pytest.mark.asyncio
async def test_embed_text():
    """Test single text embedding."""
    service = EmbeddingsService()
    
    with patch.object(service, "_get_cached") as mock_cache:
        with patch.object(service, "client") as mock_client:
            # Test cache hit
            mock_cache.return_value = [0.1] * 1536
            result = await service.embed_text("test text")
            assert len(result) == 1536
            assert mock_client.embeddings.create.not_called
            
            # Test cache miss
            mock_cache.return_value = None
            mock_response = MagicMock()
            mock_response.data = [MagicMock(embedding=[0.2] * 1536)]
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
    
    with patch.object(service, "_get_cached") as mock_cache:
        with patch.object(service, "client") as mock_client:
            # Mix of cached and uncached
            mock_cache.side_effect = [
                [0.1] * 1536,  # First cached
                None,  # Second not cached
                [0.3] * 1536,  # Third cached
            ]
            
            mock_response = MagicMock()
            mock_response.data = [MagicMock(embedding=[0.2] * 1536)]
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

