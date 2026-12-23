"""LLM response cache keyed by query + retrieved context hash."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.core.config import settings
from app.core.redis import get_redis_client


def _cache_key(question: str, context_xml: str, model: str) -> str:
    payload = f"{model}\n{question}\n{context_xml}"
    digest = hashlib.sha256(payload.encode()).hexdigest()
    return f"rag:response:{digest}"


async def get_cached_rag_response(
    question: str,
    context_xml: str,
    model: str,
) -> dict[str, Any] | None:
    if not settings.rag_response_cache_enabled:
        return None
    try:
        client = get_redis_client()
        raw = await client.get(_cache_key(question, context_xml, model))
        if raw:
            return json.loads(raw)
    except Exception:
        pass
    return None


async def set_cached_rag_response(
    question: str,
    context_xml: str,
    model: str,
    payload: dict[str, Any],
) -> None:
    if not settings.rag_response_cache_enabled:
        return
    try:
        client = get_redis_client()
        await client.setex(
            _cache_key(question, context_xml, model),
            settings.rag_response_cache_ttl_seconds,
            json.dumps(payload),
        )
    except Exception:
        pass
