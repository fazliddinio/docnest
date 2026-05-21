"""Embeddings service with Redis cache and batched API calls."""

from __future__ import annotations

import hashlib
import json
import logging
import time

import httpx
from openai import AsyncOpenAI

from app.core.config import settings
from app.core.redis import get_redis_client
from app.services.monitoring import monitoring_service

logger = logging.getLogger(__name__)


class EmbeddingsService:
    """Service for generating text embeddings using OpenAI."""

    def __init__(self):
        limits = httpx.Limits(
            max_connections=settings.openai_max_connections,
            max_keepalive_connections=min(settings.openai_max_connections, 20),
        )
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            max_retries=settings.openai_max_retries,
            timeout=settings.openai_timeout_seconds,
            http_client=httpx.AsyncClient(limits=limits),
        )
        self.model = settings.openai_embedding_model
        self.dimensions = settings.openai_embedding_dimensions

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
        cached = await self._get_cached(text)
        if cached:
            monitoring_service.record_embedding_generation(
                time.perf_counter() - start, cached=True
            )
            return cached

        try:
            response = await self.client.embeddings.create(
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

        embeddings: list[list[float] | None] = [None] * len(texts)
        cached_rows = await self._get_cached_many(texts)
        texts_to_embed: list[str] = []
        indices_to_embed: list[int] = []

        for i, (text, cached) in enumerate(zip(texts, cached_rows)):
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

                response = await self.client.embeddings.create(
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
