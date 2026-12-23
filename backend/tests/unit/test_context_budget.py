"""Unit tests for context budgeter and lost-in-the-middle ordering."""

from uuid import uuid4

from app.services.context_budget import ContextBudgeter, lost_in_middle_order
from app.services.search import SearchResultItem


def _chunk(score: float, label: str) -> SearchResultItem:
    return SearchResultItem(
        chunk_id=uuid4(),
        doc_id=uuid4(),
        score=score,
        text=label * 20,
        page_number=1,
        section_heading=None,
        is_table=False,
        document_filename=f"{label}.txt",
        document_category=None,
    )


def test_lost_in_middle_places_best_at_edges():
    chunks = [_chunk(1.0, "a"), _chunk(4.0, "d"), _chunk(3.0, "c"), _chunk(2.0, "b")]
    ordered = lost_in_middle_order(chunks)
    assert ordered[0].score == 4.0
    assert ordered[-1].score == 3.0


def test_budgeter_respects_max_chunks():
    budgeter = ContextBudgeter(token_budget=50000)
    chunks = [_chunk(float(i), f"c{i}") for i in range(10, 0, -1)]
    selected = budgeter.select_chunks(chunks, max_chunks=3)
    assert len(selected) == 3
    # The three most relevant chunks, best first and second best last
    assert [c.score for c in selected] == [10.0, 8.0, 9.0]
