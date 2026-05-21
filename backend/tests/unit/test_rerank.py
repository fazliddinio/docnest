"""Unit tests for lexical reranker."""

import pytest
from uuid import uuid4

from app.services.rerank import LexicalReranker
from app.services.search import SearchResultItem


def _item(text: str, score: float = 0.01) -> SearchResultItem:
    return SearchResultItem(
        chunk_id=uuid4(),
        doc_id=uuid4(),
        score=score,
        text=text,
        page_number=1,
        section_heading=None,
        is_table=False,
        document_filename="doc.txt",
        document_category=None,
    )


@pytest.mark.asyncio
async def test_lexical_reranker_promotes_matching_text():
    reranker = LexicalReranker()
    candidates = [
        _item("unrelated content about cats"),
        _item("PTO accrual rate is ten hours per month"),
    ]
    ranked = await reranker.rerank(
        "What is the PTO accrual rate?",
        candidates,
        top_k=1,
    )
    assert "PTO" in ranked[0].text
    assert ranked[0].score >= 1.0
