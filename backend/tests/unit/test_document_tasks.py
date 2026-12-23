"""Unit tests for the Celery document-processing pipeline.

Regression tests for the kwarg/field-name mismatch that used to crash
every Celery run (`metadata=` vs `page_metadata` / `doc_metadata` /
`chunk_metadata`). These tests stub out external infra (storage,
embeddings, Qdrant) and run a fresh in-memory SQLite DB, so they're
safe to run without Redis/Postgres/MinIO.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from app.core.database import Base
from app.models.document import (
    DocStatus,
    Document,
    DocumentChunk,
    DocumentPage,
)
from app.models.organization import Organization, OrganizationMembership, OrgRole
from app.models.user import User
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool


async def _make_session_factory() -> tuple[async_sessionmaker[AsyncSession], object]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False), engine


async def _seed_document(factory) -> Document:
    async with factory() as db:
        user = User(
            id=uuid4(),
            email="u@example.com",
            password_hash="x",
            name="U",
            is_active=True,
            email_verified=True,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        org = Organization(
            id=uuid4(),
            name="Org",
            slug="org",
            created_by_user_id=user.id,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        db.add_all([user, org])
        await db.flush()
        db.add(
            OrganizationMembership(
                id=uuid4(),
                org_id=org.id,
                user_id=user.id,
                role=OrgRole.OWNER,
                invitation_accepted_at=datetime.now(UTC),
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        )
        doc = Document(
            id=uuid4(),
            org_id=org.id,
            uploaded_by_user_id=user.id,
            filename="t.pdf",
            original_filename="t.pdf",
            storage_key=f"{org.id}/t.pdf",
            storage_bucket="bucket",
            mime_type="application/pdf",
            size_bytes=1,
            status=DocStatus.UPLOADED,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        db.add(doc)
        await db.commit()
        await db.refresh(doc)
        return doc


@pytest.mark.asyncio
async def test_parse_document_uses_page_and_doc_metadata_kwargs():
    """`_parse_document` must use page_metadata / doc_metadata, not metadata.

    Prior to the fix this raised `TypeError: 'metadata' is an invalid
    keyword argument for DocumentPage` and silently failed every
    Celery run.
    """
    from app.services.parsing import ParsedDocument, ParsedPage
    from app.tasks import document_tasks as task_module

    factory, _engine = await _make_session_factory()
    doc = await _seed_document(factory)

    fake_parsed = ParsedDocument(
        pages=[ParsedPage(page_number=1, text="hello", metadata={"k": "v"})],
        metadata={"title": "T"},
    )

    with (
        patch.object(task_module, "get_async_session", lambda: factory),
        patch.object(task_module.storage_service, "download_file", return_value=b"%PDF-1.4\n"),
        patch.object(task_module.ParserFactory, "parse_document", return_value=fake_parsed),
    ):
        result = await task_module._parse_document(doc.id)

    assert result["status"] == "success"
    assert result["page_count"] == 1

    async with factory() as db:
        from sqlalchemy import select

        refreshed = (await db.execute(select(Document).where(Document.id == doc.id))).scalar_one()
        assert refreshed.status == DocStatus.PARSED
        assert refreshed.page_count == 1
        # doc_metadata must be merged, not assigned to `metadata` (which doesn't exist)
        assert refreshed.doc_metadata["title"] == "T"
        assert "content_hash" in refreshed.doc_metadata

        page = (
            await db.execute(select(DocumentPage).where(DocumentPage.doc_id == doc.id))
        ).scalar_one()
        assert page.page_metadata == {"k": "v"}


@pytest.mark.asyncio
async def test_index_document_uses_chunk_metadata_kwarg():
    """`_index_document` must use chunk_metadata kwarg on DocumentChunk."""
    from app.services.chunking import Chunk
    from app.tasks import document_tasks as task_module

    factory, _engine = await _make_session_factory()
    doc = await _seed_document(factory)

    # Seed one parsed page so the indexer has something to chunk
    async with factory() as db:
        db.add(
            DocumentPage(
                id=uuid4(),
                doc_id=doc.id,
                page_number=1,
                raw_text="hello world",
                page_metadata={},
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        )
        await db.commit()

    fake_chunk = Chunk(
        text="hello world",
        token_count=2,
        chunk_index=0,
        page_number=1,
        section_heading=None,
        is_table_chunk=False,
        metadata={"src": "page1"},
    )

    with (
        patch.object(task_module, "get_async_session", lambda: factory),
        patch.object(task_module.chunking_service, "chunk_pages", return_value=[fake_chunk]),
        patch.object(
            task_module.embeddings_service, "embed_texts", new=AsyncMock(return_value=[[0.0] * 8])
        ),
        patch.object(task_module.qdrant_service, "ensure_collection", AsyncMock()),
        patch.object(task_module.qdrant_service, "delete_by_doc_id", AsyncMock()),
        patch.object(task_module.qdrant_service, "upsert_vectors", AsyncMock()),
    ):
        result = await task_module._index_document(doc.id)

    assert result["status"] == "success", result
    assert result["chunk_count"] == 1

    async with factory() as db:
        from sqlalchemy import select

        chunks = (
            (await db.execute(select(DocumentChunk).where(DocumentChunk.doc_id == doc.id)))
            .scalars()
            .all()
        )
        assert len(chunks) == 1
        assert chunks[0].chunk_metadata["src"] == "page1"
        assert "content_hash" in chunks[0].chunk_metadata


@pytest.mark.asyncio
async def test_parse_document_retry_clears_duplicate_pages():
    """Parse retries must not append duplicate DocumentPage rows."""
    from app.services.parsing import ParsedDocument, ParsedPage
    from app.tasks import document_tasks as task_module

    factory, _engine = await _make_session_factory()
    doc = await _seed_document(factory)

    fake_parsed = ParsedDocument(
        pages=[ParsedPage(page_number=1, text="hello", metadata={})],
        metadata={},
    )

    with (
        patch.object(task_module, "get_async_session", lambda: factory),
        patch.object(task_module.storage_service, "download_file", return_value=b"same-bytes"),
        patch.object(task_module.ParserFactory, "parse_document", return_value=fake_parsed),
    ):
        await task_module._parse_document(doc.id)
        await task_module._parse_document(doc.id)

    async with factory() as db:
        from sqlalchemy import func, select

        count = (
            await db.execute(
                select(func.count()).select_from(DocumentPage).where(DocumentPage.doc_id == doc.id)
            )
        ).scalar_one()
        assert count == 1


@pytest.mark.asyncio
async def test_index_document_always_clears_existing_chunks():
    """Indexing replaces prior chunks even when reindex=False."""
    from app.services.chunking import Chunk
    from app.tasks import document_tasks as task_module

    factory, _engine = await _make_session_factory()
    doc = await _seed_document(factory)

    async with factory() as db:
        db.add(
            DocumentPage(
                id=uuid4(),
                doc_id=doc.id,
                page_number=1,
                raw_text="hello world",
                page_metadata={},
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        )
        db.add(
            DocumentChunk(
                id=uuid4(),
                doc_id=doc.id,
                org_id=doc.org_id,
                page_number=1,
                chunk_index=0,
                text="stale",
                text_tokens=1,
                chunk_metadata={},
                embedding_model="m",
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        )
        doc.status = DocStatus.PARSED
        doc.doc_metadata = {"content_hash": "abc123"}
        await db.commit()

    fake_chunk = Chunk(
        text="hello world",
        token_count=2,
        chunk_index=0,
        page_number=1,
        metadata={"content_hash": "deadbeef"},
    )

    delete_mock = AsyncMock()
    with (
        patch.object(task_module, "get_async_session", lambda: factory),
        patch.object(task_module.chunking_service, "chunk_pages", return_value=[fake_chunk]),
        patch.object(
            task_module.embeddings_service, "embed_texts", new=AsyncMock(return_value=[[0.0] * 8])
        ),
        patch.object(task_module.qdrant_service, "ensure_collection", AsyncMock()),
        patch.object(task_module.qdrant_service, "delete_by_doc_id", delete_mock),
        patch.object(task_module.qdrant_service, "upsert_vectors", AsyncMock()),
    ):
        result = await task_module._index_document(doc.id, reindex=False)

    assert result["status"] == "success"
    delete_mock.assert_called_once_with(doc.id, doc.org_id)

    async with factory() as db:
        from sqlalchemy import select

        chunks = (
            (await db.execute(select(DocumentChunk).where(DocumentChunk.doc_id == doc.id)))
            .scalars()
            .all()
        )
        assert len(chunks) == 1
        assert chunks[0].text == "hello world"
