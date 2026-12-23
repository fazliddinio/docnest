"""Small text helpers shared by keyword search, reranking and local embeddings."""

from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)

STOPWORDS = frozenset(
    [
        "a",
        "about",
        "all",
        "an",
        "and",
        "any",
        "are",
        "at",
        "be",
        "been",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "may",
        "must",
        "of",
        "on",
        "or",
        "our",
        "should",
        "some",
        "that",
        "the",
        "these",
        "this",
        "those",
        "to",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
    ]
)


def _stem(token: str) -> str:
    """Strip common English endings, so "serviced", "services" and "service" match.

    A rough stand-in for the stemming PostgreSQL full-text search does.
    """
    if len(token) < 5 or not token.isascii() or not token.isalpha():
        return token
    for suffix in ("ing", "ed", "es", "s"):
        if token.endswith(suffix) and not token.endswith("ss"):
            token = token[: -len(suffix)]
            break
    return token.removesuffix("e")


def content_tokens(text: str, *, min_length: int = 2) -> list[str]:
    """Lowercased, stemmed words without punctuation, stopwords or very short tokens."""
    return [
        _stem(token)
        for token in _TOKEN_RE.findall(text.lower())
        if len(token) >= min_length and token not in STOPWORDS
    ]
