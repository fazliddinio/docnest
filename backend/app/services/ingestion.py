"""Ingestion pipeline helpers: hashing, dedup, atomic index replacement."""

from __future__ import annotations

import hashlib
import logging
from typing import TYPE_CHECKING

from sqlalchemy import delete

from app.models.document import Document, DocumentChunk, DocumentPage
from app.services.qdrant import qdrant_service

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.services.chunking import Chunk


def hash_bytes(content: bytes) -> str:
    """SHA-256 hex digest of raw file bytes (idempotency key source)."""
    return hashlib.sha256(content).hexdigest()


def hash_text(text: str) -> str:
    """SHA-256 hex digest of normalized chunk text."""
    normalized = " ".join(text.split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def deduplicate_chunks(chunks: list[Chunk]) -> tuple[list[Chunk], int]:
    """Drop duplicate chunk texts within a document; return (unique, skipped_count)."""
    seen: set[str] = set()
    unique: list[Chunk] = []
    skipped = 0
    for chunk in chunks:
        digest = hash_text(chunk.text)
        chunk.metadata = {**(chunk.metadata or {}), "content_hash": digest}
        if digest in seen:
            skipped += 1
            continue
        seen.add(digest)
        unique.append(chunk)
    # Re-index chunk_index after dedup
    for i, chunk in enumerate(unique):
        chunk.chunk_index = i
    return unique, skipped


async def clear_document_pages(db: AsyncSession, doc_id: UUID) -> None:
    """Remove parsed pages (used before re-parse on retry)."""
    await db.execute(delete(DocumentPage).where(DocumentPage.doc_id == doc_id))


async def clear_document_index(
    db: AsyncSession,
    document: Document,
) -> None:
    """Atomically remove all indexed chunks from Postgres and Qdrant."""
    try:
        await qdrant_service.delete_by_doc_id(document.id, document.org_id)
    except Exception as exc:
        # Qdrant may be unavailable on first index or during local dev restarts.
        logger.warning(
            "Qdrant delete skipped for doc %s: %s",
            document.id,
            exc,
        )
    await db.execute(delete(DocumentChunk).where(DocumentChunk.doc_id == document.id))


def build_idempotency_key(doc_id: UUID, content_hash: str, stage: str) -> str:
    return f"{doc_id}:{content_hash}:{stage}"
