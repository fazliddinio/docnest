"""Document processing Celery tasks."""

import contextlib
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any, NoReturn
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.celery_app import celery_app
from app.core.config import settings
from app.core.logging import get_logger
from app.core.resilience import is_transient, jittered_backoff
from app.core.tracing import span
from app.models.document import (
    DocStatus,
    Document,
    DocumentChunk,
    DocumentIndexJob,
    DocumentPage,
    IndexStatus,
)
from app.services.async_io import run_blocking, run_in_worker_loop
from app.services.chunking import PageInput, chunking_service
from app.services.embeddings import embeddings_service
from app.services.ingestion import (
    build_idempotency_key,
    clear_document_index,
    clear_document_pages,
    deduplicate_chunks,
    hash_bytes,
)
from app.services.parsing import ParserFactory
from app.services.qdrant import qdrant_service
from app.services.storage import storage_service
from app.services.tenant import assert_storage_key_belongs_to_org

task_log = get_logger("celery")


@lru_cache(maxsize=1)
def get_async_session() -> async_sessionmaker[AsyncSession]:
    """Session factory for Celery tasks, one engine per worker process."""
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    return async_sessionmaker(engine, expire_on_commit=False)


async def _parse_document(doc_id: UUID) -> dict[str, Any]:
    """Parse document content (async implementation).

    Args:
        doc_id: Document ID to parse.

    Returns:
        Result dict with status and page count.
    """
    async_session = get_async_session()

    async with async_session() as db:
        # Load document
        result = await db.execute(select(Document).where(Document.id == doc_id))
        document = result.scalar_one_or_none()

        if not document:
            return {"status": "error", "message": "Document not found"}

        try:
            assert_storage_key_belongs_to_org(document.storage_key, document.org_id)
        except PermissionError as e:
            return {"status": "error", "message": str(e)}

        # Remember the settled state: the skip check below needs it
        previous_status = document.status
        document.status = DocStatus.PARSING
        await db.commit()

        try:
            # Download file from S3
            with span("ingestion.parse", doc_id=str(doc_id)):
                content = await run_blocking(
                    storage_service.download_file,
                    document.storage_key,
                    org_id=document.org_id,
                )
                content_hash = hash_bytes(content)
            existing_meta = document.doc_metadata or {}
            parse_key = build_idempotency_key(document.id, content_hash, "parse")

            # Idempotent skip when already parsed with identical content
            if (
                previous_status in (DocStatus.PARSED, DocStatus.INDEXED)
                and existing_meta.get("content_hash") == content_hash
                and (document.page_count or 0) > 0
            ):
                document.status = previous_status
                await db.commit()
                return {
                    "status": "success",
                    "page_count": document.page_count,
                    "skipped": True,
                    "idempotency_key": parse_key,
                }

            # Safe retry: replace any partial pages from a failed attempt
            await clear_document_pages(db, document.id)

            # Parse document
            with span("ingestion.parse", doc_id=str(doc_id), phase="extract"):
                parsed = await run_blocking(
                    ParserFactory.parse_document,
                    content,
                    document.mime_type,
                )

            # Save pages
            for page in parsed.pages:
                db_page = DocumentPage(
                    doc_id=document.id,
                    page_number=page.page_number,
                    raw_text=page.text,
                    page_metadata=page.metadata,
                )
                db.add(db_page)

            # Update document
            document.status = DocStatus.PARSED
            document.page_count = parsed.page_count
            document.doc_metadata = {
                **existing_meta,
                **parsed.metadata,
                "content_hash": content_hash,
                "parse_idempotency_key": parse_key,
            }

            await db.commit()

            return {
                "status": "success",
                "page_count": parsed.page_count,
                "idempotency_key": parse_key,
            }

        except Exception as e:
            await db.rollback()
            document.status = DocStatus.FAILED
            document.error_message = str(e)
            await db.commit()

            if is_transient(e):
                raise  # Celery retries, then dead-letters
            return {"status": "error", "message": str(e)}


async def _index_document(doc_id: UUID, reindex: bool = False) -> dict[str, Any]:
    """Index document for search (async implementation).

    Args:
        doc_id: Document ID to index.
        reindex: If True, delete existing chunks first.

    Returns:
        Result dict with status and chunk count.
    """
    async_session = get_async_session()

    async with async_session() as db:
        # Load document and pages
        result = await db.execute(select(Document).where(Document.id == doc_id))
        document = result.scalar_one_or_none()

        if not document:
            return {"status": "error", "message": "Document not found"}

        previous_status = document.status

        # Create index job
        job = DocumentIndexJob(
            doc_id=document.id,
            org_id=document.org_id,
            status=IndexStatus.PROCESSING,
            embedding_model=embeddings_service.model,
            started_at=datetime.now(UTC).isoformat(),
        )
        db.add(job)

        # Update document status
        document.status = DocStatus.INDEXING
        await db.commit()

        try:
            content_hash = (document.doc_metadata or {}).get("content_hash")
            index_key = (
                build_idempotency_key(document.id, content_hash, "index") if content_hash else None
            )

            # Idempotent skip when already indexed for this content hash
            if (
                not reindex
                and previous_status == DocStatus.INDEXED
                and index_key
                and (document.doc_metadata or {}).get("index_idempotency_key") == index_key
            ):
                chunk_count = (
                    await db.execute(
                        select(func.count())
                        .select_from(DocumentChunk)
                        .where(DocumentChunk.doc_id == document.id)
                    )
                ).scalar_one()
                if chunk_count > 0:
                    document.status = DocStatus.INDEXED
                    job.status = IndexStatus.SUCCESS
                    job.chunk_count = chunk_count
                    job.completed_at = datetime.now(UTC).isoformat()
                    await db.commit()
                    return {
                        "status": "success",
                        "chunk_count": chunk_count,
                        "skipped": True,
                        "idempotency_key": index_key,
                    }

            # Always replace existing vectors/chunks (fixes re-upload leak)
            await clear_document_index(db, document)
            await db.commit()

            # Load pages
            pages = (
                await db.scalars(
                    select(DocumentPage)
                    .where(DocumentPage.doc_id == document.id)
                    .order_by(DocumentPage.page_number)
                )
            ).all()

            if not pages:
                raise ValueError("No pages found for document")

            with span("ingestion.chunk", doc_id=str(document.id)):
                page_data = [
                    PageInput(p.page_number, p.raw_text, p.page_metadata or {}) for p in pages
                ]
                chunks = chunking_service.chunk_pages(page_data)
                chunks, dedup_skipped = deduplicate_chunks(chunks)

            if not chunks:
                raise ValueError("No chunks generated from document")

            # Save chunks to database
            db_chunks = []
            for chunk in chunks:
                db_chunk = DocumentChunk(
                    doc_id=document.id,
                    org_id=document.org_id,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    text=chunk.text,
                    text_tokens=chunk.token_count,
                    section_heading=chunk.section_heading,
                    is_table_chunk=chunk.is_table_chunk,
                    chunk_metadata=chunk.metadata,
                    embedding_model=embeddings_service.model,
                )
                db.add(db_chunk)
                db_chunks.append(db_chunk)

            await db.flush()  # Get IDs

            with span("ingestion.embed", doc_id=str(document.id)):
                chunk_texts = [c.text for c in chunks]
                embeddings = await embeddings_service.embed_texts(chunk_texts)

            # Ensure Qdrant collection exists
            await qdrant_service.ensure_collection()

            # Upsert to Qdrant
            chunk_ids = [c.id for c in db_chunks]
            payloads = [
                {
                    "chunk_id": str(c.id),
                    "org_id": str(document.org_id),
                    "doc_id": str(document.id),
                    "page_number": chunk.page_number,
                    "section_heading": chunk.section_heading,
                    "is_table": chunk.is_table_chunk,
                    "content_hash": (chunk.metadata or {}).get("content_hash"),
                    "category": (document.category.value if document.category else None),
                    "uploaded_by_user_id": str(document.uploaded_by_user_id),
                    "mime_type": document.mime_type,
                    "tags": (document.doc_metadata or {}).get("tags") or [],
                    "embedding_model": embeddings_service.model,
                    "created_at": document.created_at.isoformat()
                    if document.created_at
                    else datetime.now(UTC).isoformat(),
                }
                for c, chunk in zip(db_chunks, chunks, strict=False)
            ]

            await qdrant_service.upsert_vectors(chunk_ids, embeddings, payloads)

            # Update job and document
            job.status = IndexStatus.SUCCESS
            job.chunk_count = len(chunks)
            job.completed_at = datetime.now(UTC).isoformat()

            document.status = DocStatus.INDEXED
            document.error_message = None
            document.doc_metadata = {
                **(document.doc_metadata or {}),
                "index_idempotency_key": index_key,
                "dedup_skipped_chunks": dedup_skipped,
            }

            await db.commit()

            return {
                "status": "success",
                "chunk_count": len(chunks),
                "dedup_skipped": dedup_skipped,
                "idempotency_key": index_key,
            }

        except Exception as e:
            await db.rollback()
            job.status = IndexStatus.FAILED
            job.error_message = str(e)
            job.completed_at = datetime.now(UTC).isoformat()

            document.status = DocStatus.FAILED
            document.error_message = str(e)

            await db.commit()

            if is_transient(e):
                raise  # Celery retries, then dead-letters
            return {"status": "error", "message": str(e)}


async def _cleanup_failed() -> int:
    """Clean up failed documents older than 24 hours."""
    async_session = get_async_session()

    async with async_session() as db:
        cutoff = datetime.now(UTC) - timedelta(hours=24)

        result = await db.execute(
            select(Document)
            .where(Document.status == DocStatus.FAILED)
            .where(Document.created_at < cutoff)
            .where(Document.deleted_at.is_(None))
        )
        documents = result.scalars().all()

        for doc in documents:
            # Delete from S3
            with contextlib.suppress(Exception):
                storage_service.delete_file(doc.storage_key, org_id=doc.org_id)

            # Soft delete
            doc.deleted_at = datetime.now(UTC)

        await db.commit()

        return len(documents)


def _retry_or_dead_letter(task: Any, exc: Exception, *, task_name: str, doc_id: str) -> NoReturn:
    """Retry with jitter; route to dead-letter queue after max retries."""
    if task.request.retries >= task.max_retries:
        record_dead_letter.delay(task_name, doc_id, str(exc))
        raise exc
    countdown = int(jittered_backoff(task.request.retries))
    raise task.retry(exc=exc, countdown=countdown)


@celery_app.task(name="app.tasks.document_tasks.record_dead_letter")
def record_dead_letter(
    task_name: str, doc_id: str, error: str, idempotency_key: str | None = None
) -> dict[str, str]:
    """Persist dead-letter metadata for operator review."""
    task_log.error(
        "task_dead_letter",
        task_name=task_name,
        doc_id=doc_id,
        error=error[:500],
        idempotency_key=idempotency_key,
    )
    return {"status": "dead_letter", "task": task_name, "doc_id": doc_id}


@celery_app.task(
    bind=True,
    max_retries=settings.celery_task_max_retries,
    time_limit=settings.celery_parse_time_limit,
    soft_time_limit=max(settings.celery_parse_time_limit - 120, 300),
)
def parse_document_task(
    self: Any, doc_id: str, idempotency_key: str | None = None
) -> dict[str, Any]:
    """Parse a document and extract text."""
    try:
        result = run_in_worker_loop(_parse_document(UUID(doc_id)))
        if result["status"] == "success":
            index_document_task.delay(doc_id, idempotency_key=result.get("idempotency_key"))
        return result
    except Exception as exc:
        _retry_or_dead_letter(self, exc, task_name="parse_document", doc_id=doc_id)


@celery_app.task(
    bind=True,
    max_retries=settings.celery_task_max_retries,
    time_limit=settings.celery_index_time_limit,
    soft_time_limit=max(settings.celery_index_time_limit - 300, 600),
)
def index_document_task(
    self: Any, doc_id: str, reindex: bool = False, idempotency_key: str | None = None
) -> dict[str, Any]:
    """Index a document for search."""
    try:
        return run_in_worker_loop(_index_document(UUID(doc_id), reindex))
    except Exception as exc:
        _retry_or_dead_letter(self, exc, task_name="index_document", doc_id=doc_id)


@celery_app.task
def cleanup_failed_documents() -> dict[str, int]:
    """Clean up failed documents older than 24 hours."""
    count = run_in_worker_loop(_cleanup_failed())
    return {"cleaned_up": count}


@celery_app.task
def delete_document_resources_task(doc_id: str, org_id: str, storage_key: str) -> dict[str, str]:
    """Delete document resources from S3 and Qdrant.

    Args:
        doc_id: Document ID.
        org_id: Organization ID (tenant scope).
        storage_key: S3 storage key.
    """
    try:
        org_uuid = UUID(org_id)
        assert_storage_key_belongs_to_org(storage_key, org_uuid)

        # Delete from S3
        storage_service.delete_file(storage_key, org_id=org_uuid)

        # Delete from Qdrant
        qdrant_service.delete_by_doc_id_sync(UUID(doc_id), org_uuid)

        return {"status": "success", "message": f"Resources deleted for {doc_id}"}
    except PermissionError as exc:
        return {"status": "error", "message": str(exc)}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
