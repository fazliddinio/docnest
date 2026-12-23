"""Token budgeting and lost-in-the-middle context ordering."""

from __future__ import annotations

from typing import TYPE_CHECKING

import tiktoken

from app.core.config import settings
from app.services.prompts import build_context_chunk_xml, build_retrieved_context_xml

if TYPE_CHECKING:
    from app.services.search import SearchResultItem


def lost_in_middle_order(chunks: list[SearchResultItem]) -> list[SearchResultItem]:
    """Place highest-scored chunks at the start and end of the context block."""
    ranked = sorted(chunks, key=lambda c: c.score, reverse=True)
    n = len(ranked)
    if n <= 2:
        return ranked

    slots: list[SearchResultItem | None] = [None] * n
    left, right = 0, n - 1
    for i, chunk in enumerate(ranked):
        if i % 2 == 0:
            slots[left] = chunk
            left += 1
        else:
            slots[right] = chunk
            right -= 1
    return [c for c in slots if c is not None]


class ContextBudgeter:
    """Fit retrieved chunks into a token budget for the LLM context window."""

    def __init__(
        self,
        *,
        token_budget: int | None = None,
        output_reserve: int | None = None,
        safety_margin: int | None = None,
        system_prompt_tokens: int = 400,
        question_tokens: int = 50,
    ):
        self.token_budget = token_budget or settings.rag_context_token_budget
        self.output_reserve = output_reserve or settings.rag_output_token_reserve
        self.safety_margin = safety_margin or settings.rag_context_safety_margin
        self.system_prompt_tokens = system_prompt_tokens
        self.question_tokens = question_tokens
        self.encoding = tiktoken.get_encoding("cl100k_base")

    def count_tokens(self, text: str) -> int:
        return len(self.encoding.encode(text))

    def chunk_xml_tokens(self, source: SearchResultItem, index: int) -> tuple[str, int]:
        xml = build_context_chunk_xml(
            index=index,
            doc_id=str(source.doc_id),
            chunk_id=str(source.chunk_id),
            filename=source.document_filename,
            page_number=source.page_number,
            section_heading=source.section_heading,
            content=source.text,
        )
        return xml, self.count_tokens(xml)

    def select_chunks(
        self,
        chunks: list[SearchResultItem],
        *,
        max_chunks: int | None = None,
    ) -> list[SearchResultItem]:
        if not chunks:
            return []

        # Choose by relevance first and reorder at the end: the reordering puts the
        # second-best chunk last, where a cut to max_chunks would drop it.
        ranked = sorted(chunks, key=lambda c: c.score, reverse=True)[: max_chunks or None]

        overhead = (
            self.system_prompt_tokens
            + self.question_tokens
            + self.output_reserve
            + self.safety_margin
        )
        remaining = max(self.token_budget - overhead, 256)

        selected: list[SearchResultItem] = []
        used = 0
        for i, chunk in enumerate(ranked, start=1):
            _, tokens = self.chunk_xml_tokens(chunk, i)
            if used + tokens > remaining and selected:
                break
            if used + tokens > remaining:
                continue
            selected.append(chunk)
            used += tokens

        return lost_in_middle_order(selected or ranked[:1])

    def build_context_xml(self, chunks: list[SearchResultItem]) -> str:
        parts: list[str] = []
        for i, chunk in enumerate(chunks, start=1):
            xml, _ = self.chunk_xml_tokens(chunk, i)
            parts.append(xml)
        return build_retrieved_context_xml(parts)
