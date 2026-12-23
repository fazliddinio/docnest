"""Pluggable rerankers for second-stage relevance scoring."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import replace
from itertools import pairwise
from typing import TYPE_CHECKING

import httpx

from app.core.config import settings
from app.services.text import content_tokens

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
    """Term-coverage reranker: no model, no API call, works offline.

    The score is comparable with `rag_min_relevance_score`: it starts from the better of
    "share of query terms present in the chunk" and the vector similarity (both 0-1), then
    adds small bonuses for adjacent query terms and a section heading.
    """

    async def rerank(
        self,
        query: str,
        candidates: list[SearchResultItem],
        top_k: int,
    ) -> list[SearchResultItem]:
        terms = list(dict.fromkeys(content_tokens(query)))
        if not terms:
            return candidates[:top_k]
        bigrams = list(pairwise(terms))

        scored: list[SearchResultItem] = []
        for item in candidates:
            tokens = content_tokens(item.text)
            present = set(tokens)
            adjacent = set(pairwise(tokens))
            coverage = sum(term in present for term in terms) / len(terms)
            phrases = sum(b in adjacent for b in bigrams) / len(bigrams) if bigrams else 0.0
            score = (
                max(coverage, item.semantic_score or 0.0)
                + 0.2 * phrases
                + (0.05 if item.section_heading and coverage else 0.0)
                + 0.01 * item.score  # keep the fused order for ties
            )
            scored.append(replace(item, score=score))

        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[:top_k]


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
