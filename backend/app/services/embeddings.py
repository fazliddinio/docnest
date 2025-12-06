"""OpenAI embeddings service."""

import hashlib
import json
from typing import Any

import redis.asyncio as redis
from openai import AsyncOpenAI

from app.core.config import settings


class EmbeddingsService:
    """Service for generating text embeddings using OpenAI."""
    
    def __init__(self):
        """Initialize the embeddings service."""
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        self.model = settings.openai_embedding_model
        self.dimensions = settings.openai_embedding_dimensions
        self._redis: redis.Redis | None = None
    
    async def _get_redis(self) -> redis.Redis:
        """Get or create Redis connection."""
        if self._redis is None:
            self._redis = redis.from_url(
                settings.redis_url,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
        return self._redis
    
    def _get_cache_key(self, text: str) -> str:
        """Generate cache key for text embedding.
        
        Args:
            text: The text to generate key for.
            
        Returns:
            Cache key string.
        """
        text_hash = hashlib.sha256(text.encode()).hexdigest()
        return f"embedding:{self.model}:{text_hash}"
    
    async def _get_cached(self, text: str) -> list[float] | None:
        """Get cached embedding if available.
        
        Args:
            text: The text to look up.
            
        Returns:
            Cached embedding or None.
        """
        try:
            redis_client = await self._get_redis()
            cache_key = self._get_cache_key(text)
            cached = await redis_client.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception:
            pass
        return None
    
    async def _set_cached(self, text: str, embedding: list[float]) -> None:
        """Cache an embedding.
        
        Args:
            text: The text that was embedded.
            embedding: The embedding vector.
        """
        try:
            redis_client = await self._get_redis()
            cache_key = self._get_cache_key(text)
            # Cache for 30 days
            await redis_client.setex(
                cache_key,
                2592000,
                json.dumps(embedding),
            )
        except Exception:
            pass
    
    async def embed_text(self, text: str) -> list[float]:
        """Generate embedding for a single text.
        
        Args:
            text: The text to embed.
            
        Returns:
            Embedding vector as list of floats.
        """
        import logging
        logger = logging.getLogger(__name__)
        
        # Check cache first
        cached = await self._get_cached(text)
        if cached:
            return cached
        
        # Generate embedding
        try:
            logger.info(f"Generating embedding with model: {self.model}")
            response = await self.client.embeddings.create(
                model=self.model,
                input=text,
                dimensions=self.dimensions,
            )
            
            embedding = response.data[0].embedding
            
            # Cache the result
            await self._set_cached(text, embedding)
            
            return embedding
        except Exception as e:
            logger.error(f"Embedding generation failed: {e}")
            raise
    
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for multiple texts.
        
        Uses batching for efficiency (max 100 texts per API call).
        
        Args:
            texts: List of texts to embed.
            
        Returns:
            List of embedding vectors.
        """
        if not texts:
            return []
        
        embeddings = [None] * len(texts)
        texts_to_embed = []
        indices_to_embed = []
        
        # Check cache for each text
        for i, text in enumerate(texts):
            cached = await self._get_cached(text)
            if cached:
                embeddings[i] = cached
            else:
                texts_to_embed.append(text)
                indices_to_embed.append(i)
        
        # Generate embeddings for uncached texts in batches
        if texts_to_embed:
            batch_size = 100
            for batch_start in range(0, len(texts_to_embed), batch_size):
                batch_end = min(batch_start + batch_size, len(texts_to_embed))
                batch_texts = texts_to_embed[batch_start:batch_end]
                batch_indices = indices_to_embed[batch_start:batch_end]
                
                response = await self.client.embeddings.create(
                    model=self.model,
                    input=batch_texts,
                    dimensions=self.dimensions,
                )
                
                for j, data in enumerate(response.data):
                    idx = batch_indices[j]
                    embeddings[idx] = data.embedding
                    # Cache the result
                    await self._set_cached(batch_texts[j], data.embedding)
        
        return embeddings
    
    async def close(self) -> None:
        """Close connections."""
        if self._redis:
            await self._redis.close()


# Singleton instance
embeddings_service = EmbeddingsService()
