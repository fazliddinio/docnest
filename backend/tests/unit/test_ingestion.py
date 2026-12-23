"""Unit tests for ingestion helpers."""

from uuid import uuid4

from app.services.chunking import Chunk
from app.services.ingestion import (
    build_idempotency_key,
    deduplicate_chunks,
    hash_bytes,
    hash_text,
)


def test_hash_bytes_deterministic():
    assert hash_bytes(b"abc") == hash_bytes(b"abc")
    assert hash_bytes(b"abc") != hash_bytes(b"abcd")


def test_hash_text_normalizes_whitespace():
    assert hash_text("hello  world") == hash_text("hello world")


def test_deduplicate_chunks_skips_identical_text():
    chunks = [
        Chunk(text="same text", chunk_index=0, page_number=1, token_count=2),
        Chunk(text="same text", chunk_index=1, page_number=1, token_count=2),
        Chunk(text="different", chunk_index=2, page_number=2, token_count=1),
    ]
    unique, skipped = deduplicate_chunks(chunks)
    assert skipped == 1
    assert len(unique) == 2
    assert unique[0].chunk_index == 0
    assert unique[1].chunk_index == 1
    assert all("content_hash" in c.metadata for c in unique)


def test_build_idempotency_key():
    doc_id = uuid4()
    key = build_idempotency_key(doc_id, "abc123", "parse")
    assert str(doc_id) in key
    assert "abc123" in key
    assert key.endswith(":parse")
