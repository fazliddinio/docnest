"""Citation parsing and validation for RAG outputs."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from uuid import UUID

    from app.services.search import SearchResultItem

# Parseable citation format: [doc_id:chunk_id]
CITATION_PATTERN = re.compile(
    r"\[([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
    r":([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\]"
)


def format_citation(doc_id: UUID, chunk_id: UUID) -> str:
    return f"[{doc_id}:{chunk_id}]"


def parse_citations(text: str) -> list[tuple[str, str]]:
    return CITATION_PATTERN.findall(text)


def allowed_citation_keys(sources: list[SearchResultItem]) -> set[tuple[str, str]]:
    return {(str(s.doc_id), str(s.chunk_id)) for s in sources}


def validate_citations(
    answer: str,
    declared_citations: list[str],
    sources: list[SearchResultItem],
    *,
    refused: bool = False,
) -> tuple[bool, str]:
    """Return (is_valid, error_message)."""
    allowed = allowed_citation_keys(sources)
    inline = parse_citations(answer)

    if refused:
        if inline:
            return False, "refused=true but inline citations present"
        if declared_citations:
            return False, "refused=true but citations array is non-empty"
        return True, ""

    for doc_id, chunk_id in inline:
        if (doc_id, chunk_id) not in allowed:
            return False, f"inline citation [{doc_id}:{chunk_id}] not in retrieved context"

    for ref in declared_citations:
        parts = ref.split(":", maxsplit=1)
        if len(parts) != 2:
            return False, f"malformed citation ref {ref!r}"
        doc_id, chunk_id = parts
        if (doc_id, chunk_id) not in allowed:
            return False, f"declared citation {ref!r} not in retrieved context"

    declared_set = set(declared_citations)
    inline_set = {f"{d}:{c}" for d, c in inline}
    if inline_set and not inline_set.issubset(declared_set):
        missing = inline_set - declared_set
        return False, f"citations array missing refs: {', '.join(sorted(missing))}"

    return True, ""


def sources_for_citations(
    answer: str,
    declared_citations: list[str],
    sources: list[SearchResultItem],
) -> list[SearchResultItem]:
    """Map citation refs to source items (deduped, order preserved)."""
    keys = [f"{d}:{c}" for d, c in parse_citations(answer)]
    if not keys and declared_citations:
        keys = list(declared_citations)
    by_key = {(str(s.doc_id), str(s.chunk_id)): s for s in sources}
    seen: set[tuple[str, str]] = set()
    result: list[SearchResultItem] = []
    for key in keys:
        parts = key.split(":", maxsplit=1)
        if len(parts) != 2:
            continue
        pair = (parts[0], parts[1])
        if pair in seen:
            continue
        if pair in by_key:
            seen.add(pair)
            result.append(by_key[pair])
    return result
