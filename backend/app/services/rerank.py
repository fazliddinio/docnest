"""Pluggable rerankers for second-stage relevance scoring."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import replace
from typing import TYPE_CHECKING

import httpx

from app.core.config import settings

if TYPE_CHECKING:
    from app.services.search import SearchResultItem

logger = logging.getLogger(__name__)


class BaseReranker(ABC):
    @abstractmethod
    async def rerank(
        self,
        query: str,
        candidates: list[SearchResultItem],
        top_k: int,
    ) -> list[SearchResultItem]:
        pass


class NoOpReranker(BaseReranker):
    async def rerank(
        self,
        query: str,
        candidates: list[SearchResultItem],
        top_k: int,
    ) -> list[SearchResultItem]:
        return candidates[:top_k]


class LexicalReranker(BaseReranker):
    """Lightweight token-overlap reranker (offline-safe, no extra deps)."""

    _STOPWORDS = {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "what",
        "when", "where", "who", "why", "how", "does", "do", "did", "for",
        "in", "on", "at", "by", "with", "and", "or", "but", "to", "of",
        "this", "that", "our", "any", "some", "all",
    }

    async def rerank(
        self,
        query: str,
        candidates: list[SearchResultItem],
        top_k: int,
    ) -> list[SearchResultItem]:
        query_tokens = {
            t.lower()
            for t in query.split()
            if len(t) > 2 and t.lower() not in self._STOPWORDS
        }
        query_lc = query.lower()
        if not query_tokens:
            return candidates[:top_k]

        scored: list[tuple[float, SearchResultItem]] = []
        for item in candidates:
            text = item.text.lower()
            overlap = sum(1 for t in query_tokens if t in text)
            phrase_bonus = 0.0
            if len(query_tokens) >= 2:
                # Boost when multi-word query fragments appear verbatim
                words = query_lc.split()
                for i in range(len(words) - 1):
                    bigram = f"{words[i]} {words[i + 1]}"
                    if len(bigram) > 5 and bigram in text:
                        phrase_bonus += 2.0
            heading_bonus = 1.0 if item.section_heading else 0.0
            keyword_component = (item.keyword_score or 0.0) * 5.0
            semantic_component = (item.semantic_score or 0.0) * 0.5
            score = (
                overlap * 2.0
                + phrase_bonus
                + heading_bonus
                + keyword_component
                + semantic_component
                + item.score * 0.01
            )
            scored.append((score, item))

        scored.sort(key=lambda x: x[0], reverse=True)
        results: list[SearchResultItem] = []
        for score, item in scored[:top_k]:
            results.append(replace(item, score=score))
        return results


class CohereReranker(BaseReranker):
    """Cohere Rerank API (cross-encoder quality without local model)."""

    async def rerank(
        self,
        query: str,
        candidates: list[SearchResultItem],
        top_k: int,
    ) -> list[SearchResultItem]:
        if not candidates:
            return []
        if not settings.cohere_api_key:
            logger.warning("cohere_api_key not set; falling back to lexical reranker")
            return await LexicalReranker().rerank(query, candidates, top_k)

        docs = [c.text[:4000] for c in candidates]
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://api.cohere.ai/v1/rerank",
                headers={
                    "Authorization": f"Bearer {settings.cohere_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.cohere_rerank_model,
                    "query": query,
                    "documents": docs,
                    "top_n": min(top_k, len(docs)),
                },
            )
            resp.raise_for_status()
            data = resp.json()

        results: list[SearchResultItem] = []
        for entry in data.get("results", []):
            item = candidates[entry["index"]]
            results.append(replace(item, score=float(entry["relevance_score"])))
        return results


def get_reranker() -> BaseReranker:
    backend = settings.search_reranker.lower()
    if backend == "none":
        return NoOpReranker()
    if backend == "cohere":
        return CohereReranker()
    return LexicalReranker()
