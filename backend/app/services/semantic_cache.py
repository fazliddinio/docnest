"""Semantic search cache for near-duplicate queries (embedding similarity)."""

from __future__ import annotations

import json
import math
from typing import TYPE_CHECKING, Any

from app.core.config import settings
from app.core.redis import get_redis_client

if TYPE_CHECKING:
    from uuid import UUID


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _org_cache_key(org_id: UUID) -> str:
    return f"semantic_search_cache:{org_id}"


async def lookup_semantic_cache(
    org_id: UUID,
    query_embedding: list[float],
) -> list[dict[str, Any]] | None:
    """Return cached chunk hits if a prior query embedding is similar enough."""
    if not settings.semantic_search_cache_enabled:
        return None
    try:
        client = get_redis_client()
        key = _org_cache_key(org_id)
        entries_raw = await client.lrange(key, 0, settings.semantic_search_cache_max_entries - 1)
        threshold = settings.semantic_search_cache_similarity_threshold
        for raw in entries_raw:
            entry = json.loads(raw)
            sim = _cosine_similarity(query_embedding, entry["embedding"])
            if sim >= threshold:
                return entry["results"]
    except Exception:
        pass
    return None


async def store_semantic_cache(
    org_id: UUID,
    query: str,
    query_embedding: list[float],
    results: list[dict[str, Any]],
) -> None:
    if not settings.semantic_search_cache_enabled:
        return
    try:
        client = get_redis_client()
        key = _org_cache_key(org_id)
        payload = json.dumps(
            {
                "query": query[:500],
                "embedding": query_embedding,
                "results": results,
            }
        )
        pipe = client.pipeline()
        pipe.lpush(key, payload)
        pipe.ltrim(key, 0, settings.semantic_search_cache_max_entries - 1)
        pipe.expire(key, settings.semantic_search_cache_ttl_seconds)
        await pipe.execute()
    except Exception:
        pass
