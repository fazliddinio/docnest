"""Reciprocal Rank Fusion for combining ranked retrieval lists."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from uuid import UUID

T = TypeVar("T")


def reciprocal_rank_fusion(
    ranked_lists: list[list[T]],
    key_fn,
    k: int = 60,
    limit: int = 10,
) -> list[tuple[T, float]]:
    """Fuse multiple ranked lists with standard RRF (equal weight per list).

    Score for item i: sum over lists L of 1 / (k + rank_L(i))
    """
    scores: dict[UUID, float] = {}
    item_map: dict[UUID, T] = {}

    for ranked in ranked_lists:
        for rank, item in enumerate(ranked, start=1):
            item_id = key_fn(item)
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
            item_map[item_id] = item

    fused = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:limit]
    return [(item_map[item_id], score) for item_id, score in fused]
