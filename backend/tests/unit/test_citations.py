"""Unit tests for citation parsing and validation."""

from uuid import uuid4

from app.services.citations import (
    format_citation,
    parse_citations,
    validate_citations,
)
from app.services.search import SearchResultItem


def _source(doc_id=None, chunk_id=None, text="fact text"):
    doc_id = doc_id or uuid4()
    chunk_id = chunk_id or uuid4()
    return SearchResultItem(
        chunk_id=chunk_id,
        doc_id=doc_id,
        score=2.0,
        text=text,
        page_number=1,
        section_heading=None,
        is_table=False,
        document_filename="a.txt",
        document_category=None,
    )


def test_parse_citations():
    doc = uuid4()
    chunk = uuid4()
    text = f"Answer [{doc}:{chunk}] here."
    assert parse_citations(text) == [(str(doc), str(chunk))]


def test_validate_citations_rejects_unknown_ref():
    source = _source()
    answer = f"Claim {format_citation(uuid4(), uuid4())}"
    valid, err = validate_citations(answer, [], [source])
    assert not valid
    assert "not in retrieved context" in err


def test_validate_citations_accepts_valid_ref():
    source = _source()
    ref = f"{source.doc_id}:{source.chunk_id}"
    answer = f"Claim {format_citation(source.doc_id, source.chunk_id)}"
    valid, err = validate_citations(answer, [ref], [source])
    assert valid
    assert err == ""
