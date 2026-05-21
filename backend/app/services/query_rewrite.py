"""Standalone query rewriting for conversational RAG."""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)

_REWRITE_CACHE: dict[str, str] = {}


def _cache_key(question: str, history: list[dict[str, str]]) -> str:
    payload = json.dumps(
        {"q": question, "h": history},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _format_history(history: list[dict[str, str]]) -> str:
    lines = []
    for msg in history[-6:]:
        role = msg.get("role", "user")
        content = msg.get("content", "").strip()
        if content:
            lines.append(f"{role.capitalize()}: {content}")
    return "\n".join(lines)


class QueryRewriteService:
    """Rewrite follow-up questions into standalone retrieval queries."""

    def __init__(self) -> None:
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )

    async def rewrite(
        self,
        question: str,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> str:
        history = conversation_history or []
        if not history:
            return question

        key = _cache_key(question, history)
        if settings.query_rewrite_cache_enabled and key in _REWRITE_CACHE:
            return _REWRITE_CACHE[key]

        if not settings.openai_api_key:
            # Offline / dev fallback: concatenate last user turn
            prior = " ".join(
                m["content"]
                for m in history
                if m.get("role") == "user"
            )
            rewritten = f"{prior} {question}".strip()
        else:
            prompt = (
                "Rewrite the follow-up question into a standalone search query "
                "that preserves all necessary context from the conversation. "
                "Return ONLY the rewritten query, no explanation.\n\n"
                f"Conversation:\n{_format_history(history)}\n\n"
                f"Follow-up question: {question}\n\n"
                "Standalone query:"
            )
            response = await self.client.chat.completions.create(
                model=settings.query_rewrite_model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=120,
                temperature=0.0,
            )
            rewritten = (response.choices[0].message.content or question).strip()

        if settings.query_rewrite_cache_enabled:
            _REWRITE_CACHE[key] = rewritten
        return rewritten or question


query_rewrite_service = QueryRewriteService()
