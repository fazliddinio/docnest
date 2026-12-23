"""Embeddings service with Redis cache and batched API calls."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import time
from collections import Counter

import httpx
from openai import AsyncOpenAI

from app.core.config import settings
from app.core.redis import get_redis_client
from app.services.monitoring import monitoring_service
from app.services.text import content_tokens

logger = logging.getLogger(__name__)


def hashed_bow_vector(text: str, dim: int) -> list[float]:
    """Offline stand-in for an embedding model: a signed, hashed bag of words.

    Texts that share words get similar vectors, so the vector half of hybrid search does
    something sensible without an API key. It knows nothing about synonyms or meaning.
    """
    vector = [0.0] * dim
    for token, count in Counter(content_tokens(text)).items():
        digest = int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "big")
        sign = 1.0 if digest & 1 else -1.0
        vector[(digest >> 1) % dim] += sign * (1.0 + math.log(count))
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        vector[0] = 1.0  # cosine distance is undefined for a zero vector
        return vector
    return [v / norm for v in vector]


class EmbeddingsService:
    """Service for generating text embeddings (OpenAI API or local dev fallback)."""

    def __init__(self) -> None:
        self.use_local = settings.embedding_provider == "local"
        self.model = "local-hashed-bow" if self.use_local else settings.openai_embedding_model
        self.dimensions = settings.openai_embedding_dimensions
        self.client: AsyncOpenAI | None = None
        if not self.use_local:
            limits = httpx.Limits(
                max_connections=settings.openai_max_connections,
                max_keepalive_connections=min(settings.openai_max_connections, 20),
            )
            self.client = AsyncOpenAI(
                api_key=settings.openai_embedding_api_key or settings.openai_api_key,
                base_url=settings.openai_embedding_base_url or settings.openai_base_url,
                max_retries=settings.openai_max_retries,
                timeout=settings.openai_timeout_seconds,
                http_client=httpx.AsyncClient(limits=limits),
            )
            if not (settings.openai_embedding_api_key or settings.openai_api_key):
                logger.warning(
                    "No embedding API key configured; set EMBEDDING_PROVIDER=local for dev"
                )

    def _api(self) -> AsyncOpenAI:
        if self.client is None:
            raise RuntimeError("No embedding API client: EMBEDDING_PROVIDER is 'local'")
        return self.client

    def _get_cache_key(self, text: str) -> str:
        text_hash = hashlib.sha256(text.encode()).hexdigest()
        return f"embedding:{self.model}:{text_hash}"

    async def _get_cached_many(self, texts: list[str]) -> list[list[float] | None]:
        if not settings.embedding_cache_enabled or not texts:
            return [None] * len(texts)
        try:
            client = get_redis_client()
            keys = [self._get_cache_key(t) for t in texts]
            values = await client.mget(keys)
            out: list[list[float] | None] = []
            for raw in values:
                out.append(json.loads(raw) if raw else None)
            return out
        except Exception as exc:
            from app.core.degradation import warn_degraded

            warn_degraded("embedding_cache", "redis_unavailable", error_type=type(exc).__name__)
            return [None] * len(texts)

    async def _get_cached(self, text: str) -> list[float] | None:
        rows = await self._get_cached_many([text])
        return rows[0]

    async def _set_cached(self, text: str, embedding: list[float]) -> None:
        if not settings.embedding_cache_enabled:
            return
        try:
            client = get_redis_client()
            await client.setex(
                self._get_cache_key(text),
                settings.embedding_cache_ttl_seconds,
                json.dumps(embedding),
            )
        except Exception:
            pass

    async def embed_text(self, text: str) -> list[float]:
        start = time.perf_counter()
        if self.use_local:
            embedding = hashed_bow_vector(text, self.dimensions)
            monitoring_service.record_embedding_generation(
                time.perf_counter() - start, cached=False
            )
            return embedding

        cached = await self._get_cached(text)
        if cached:
            monitoring_service.record_embedding_generation(time.perf_counter() - start, cached=True)
            return cached

        try:
            response = await self._api().embeddings.create(
                model=self.model,
                input=text,
                dimensions=self.dimensions,
            )
            embedding = response.data[0].embedding
            await self._set_cached(text, embedding)
            monitoring_service.record_embedding_generation(
                time.perf_counter() - start, cached=False
            )
            monitoring_service.record_llm_usage(
                endpoint="embed",
                org_id=None,
                model=self.model,
                tokens_in=int(getattr(response.usage, "total_tokens", 0) or 0),
                tokens_out=0,
            )
            return embedding
        except Exception as e:
            logger.error("Embedding generation failed: %s", e)
            raise

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        if self.use_local:
            t0 = time.perf_counter()
            vectors = [hashed_bow_vector(text, self.dimensions) for text in texts]
            monitoring_service.record_embedding_generation(time.perf_counter() - t0, cached=False)
            return vectors

        embeddings: list[list[float] | None] = [None] * len(texts)
        cached_rows = await self._get_cached_many(texts)
        texts_to_embed: list[str] = []
        indices_to_embed: list[int] = []

        for i, (text, cached) in enumerate(zip(texts, cached_rows, strict=False)):
            if cached is not None:
                embeddings[i] = cached
                monitoring_service.record_embedding_generation(0.0, cached=True)
            else:
                texts_to_embed.append(text)
                indices_to_embed.append(i)

        batch_size = settings.embedding_batch_size
        if texts_to_embed:
            for batch_start in range(0, len(texts_to_embed), batch_size):
                batch_end = min(batch_start + batch_size, len(texts_to_embed))
                batch_texts = texts_to_embed[batch_start:batch_end]
                batch_indices = indices_to_embed[batch_start:batch_end]
                t0 = time.perf_counter()

                response = await self._api().embeddings.create(
                    model=self.model,
                    input=batch_texts,
                    dimensions=self.dimensions,
                )

                monitoring_service.record_embedding_generation(
                    time.perf_counter() - t0, cached=False
                )
                monitoring_service.record_llm_usage(
                    endpoint="embed_batch",
                    org_id=None,
                    model=self.model,
                    tokens_in=int(getattr(response.usage, "total_tokens", 0) or 0),
                    tokens_out=0,
                )

                for j, data in enumerate(response.data):
                    idx = batch_indices[j]
                    embeddings[idx] = data.embedding
                    await self._set_cached(batch_texts[j], data.embedding)

        if any(e is None for e in embeddings):
            raise RuntimeError("embedding batch incomplete")
        return embeddings  # type: ignore[return-value]


# Singleton instance
embeddings_service = EmbeddingsService()
