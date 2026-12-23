"""Standalone query rewriting for conversational RAG."""

from __future__ import annotations

import hashlib
import json
import logging

from openai import AsyncOpenAI

from app.core.config import settings
from app.services.prompts import (
    build_query_rewrite_system_prompt,
    build_query_rewrite_user_message,
    format_conversation_xml,
    query_rewrite_model_name,
    sanitize_xml_text,
)

logger = logging.getLogger(__name__)

_REWRITE_CACHE: dict[str, str] = {}


def _cache_key(question: str, history: list[dict[str, str]]) -> str:
    payload = json.dumps(
        {"q": question, "h": history},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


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
            prior = " ".join(m["content"] for m in history if m.get("role") == "user")
            rewritten = sanitize_xml_text(f"{prior} {question}".strip(), 200)
        else:
            history_xml = format_conversation_xml(history)
            response = await self.client.chat.completions.create(
                model=query_rewrite_model_name(),
                messages=[
                    {
                        "role": "system",
                        "content": build_query_rewrite_system_prompt(),
                    },
                    {
                        "role": "user",
                        "content": build_query_rewrite_user_message(
                            history_xml,
                            question,
                        ),
                    },
                ],
                max_tokens=120,
                temperature=0.0,
            )
            rewritten = sanitize_xml_text(
                (response.choices[0].message.content or question).strip(),
                200,
            )

        if settings.query_rewrite_cache_enabled:
            _REWRITE_CACHE[key] = rewritten
        return rewritten or question


query_rewrite_service = QueryRewriteService()
