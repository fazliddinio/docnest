"""Document processing Celery tasks."""

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID

from celery import shared_task
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.celery_app import celery_app
from app.core.config import settings
from app.models.document import (
    DocStatus,
    Document,
    DocumentChunk,
    DocumentIndexJob,
    DocumentPage,
    IndexStatus,
)
from app.services.chunking import chunking_service
from app.services.embeddings import embeddings_service
from app.services.parsing import ParserFactory
from app.services.qdrant import qdrant_service
from app.services.storage import storage_service
from app.services.tenant import assert_storage_key_belongs_to_org


def get_async_session():
    """Create an async session for Celery tasks."""
    engine = create_async_engine(settings.database_url)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return async_session


async def _parse_document(doc_id: UUID) -> dict:
    """Parse document content (async implementation).
    
    Args:
        doc_id: Document ID to parse.
        
    Returns:
        Result dict with status and page count.
    """
    async_session = get_async_session()
    
    async with async_session() as db:
        # Load document
        result = await db.execute(
            select(Document).where(Document.id == doc_id)
        )
        document = result.scalar_one_or_none()
        
        if not document:
            return {"status": "error", "message": "Document not found"}

        try:
            assert_storage_key_belongs_to_org(document.storage_key, document.org_id)
        except PermissionError as e:
            return {"status": "error", "message": str(e)}
        
        # Update status to parsing
        document.status = DocStatus.PARSING
        await db.commit()
        
        try:
            # Download file from S3
            content = storage_service.download_file(
                document.storage_key,
                org_id=document.org_id,
            )
            
            # Parse document
            parsed = ParserFactory.parse_document(content, document.mime_type)
            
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
            document.doc_metadata = {**(document.doc_metadata or {}), **parsed.metadata}
            
            await db.commit()
            
            return {
                "status": "success",
                "page_count": parsed.page_count,
            }
            
        except Exception as e:
            document.status = DocStatus.FAILED
            document.error_message = str(e)
            await db.commit()
            
            return {"status": "error", "message": str(e)}


async def _index_document(doc_id: UUID, reindex: bool = False) -> dict:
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
        result = await db.execute(
            select(Document).where(Document.id == doc_id)
        )
        document = result.scalar_one_or_none()
        
        if not document:
            return {"status": "error", "message": "Document not found"}
        
        # Create index job
        job = DocumentIndexJob(
            doc_id=document.id,
            org_id=document.org_id,
            status=IndexStatus.PROCESSING,
            embedding_model=settings.openai_embedding_model,
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        db.add(job)
        
        # Update document status
        document.status = DocStatus.INDEXING
        await db.commit()
        
        try:
            # If reindexing, delete existing chunks
            if reindex:
                # Delete from Qdrant
                qdrant_service.delete_by_doc_id(document.id, document.org_id)
                
                # Delete from database
                await db.execute(
                    DocumentChunk.__table__.delete().where(
                        DocumentChunk.doc_id == document.id
                    )
                )
                await db.commit()
            
            # Load pages
            result = await db.execute(
                select(DocumentPage)
                .where(DocumentPage.doc_id == document.id)
                .order_by(DocumentPage.page_number)
            )
            pages = result.scalars().all()
            
            if not pages:
                raise ValueError("No pages found for document")
            
            # Chunk all pages
            page_data = [(p.page_number, p.raw_text) for p in pages]
            chunks = chunking_service.chunk_pages(page_data)
            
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
                    embedding_model=settings.openai_embedding_model,
                )
                db.add(db_chunk)
                db_chunks.append(db_chunk)
            
            await db.flush()  # Get IDs
            
            # Generate embeddings
            chunk_texts = [c.text for c in chunks]
            embeddings = await embeddings_service.embed_texts(chunk_texts)
            
            # Ensure Qdrant collection exists
            qdrant_service.ensure_collection()
            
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
                    "embedding_model": settings.openai_embedding_model,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
                for c, chunk in zip(db_chunks, chunks)
            ]
            
            qdrant_service.upsert_vectors(chunk_ids, embeddings, payloads)
            
            # Update job and document
            job.status = IndexStatus.SUCCESS
            job.chunk_count = len(chunks)
            job.completed_at = datetime.now(timezone.utc).isoformat()
            
            document.status = DocStatus.INDEXED
            
            await db.commit()
            
            return {
                "status": "success",
                "chunk_count": len(chunks),
            }
            
        except Exception as e:
            job.status = IndexStatus.FAILED
            job.error_message = str(e)
            job.completed_at = datetime.now(timezone.utc).isoformat()
            
            document.status = DocStatus.FAILED
            document.error_message = str(e)
            
            await db.commit()
            
            return {"status": "error", "message": str(e)}


async def _cleanup_failed():
    """Clean up failed documents older than 24 hours."""
    async_session = get_async_session()
    
    async with async_session() as db:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        
        result = await db.execute(
            select(Document)
            .where(Document.status == DocStatus.FAILED)
            .where(Document.created_at < cutoff)
            .where(Document.deleted_at.is_(None))
        )
        documents = result.scalars().all()
        
        for doc in documents:
            # Delete from S3
            try:
                storage_service.delete_file(doc.storage_key, org_id=doc.org_id)
            except Exception:
                pass
            
            # Soft delete
            doc.deleted_at = datetime.now(timezone.utc)
        
        await db.commit()
        
        return len(documents)


@celery_app.task(
    bind=True,
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def parse_document_task(self, doc_id: str):
    """Parse a document and extract text.
    
    Args:
        doc_id: Document ID as string.
    """
    try:
        result = asyncio.run(_parse_document(UUID(doc_id)))
        
        if result["status"] == "success":
            # Chain to indexing task
            index_document_task.delay(doc_id)
        
        return result
    except Exception as exc:
        self.retry(exc=exc)


@celery_app.task(
    bind=True,
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def index_document_task(self, doc_id: str, reindex: bool = False):
    """Index a document for search.
    
    Args:
        doc_id: Document ID as string.
        reindex: If True, delete existing chunks first.
    """
    try:
        result = asyncio.run(_index_document(UUID(doc_id), reindex))
        return result
    except Exception as exc:
        self.retry(exc=exc)


@celery_app.task
def cleanup_failed_documents():
    """Clean up failed documents older than 24 hours."""
    count = asyncio.run(_cleanup_failed())
    return {"cleaned_up": count}


@celery_app.task
def delete_document_resources_task(doc_id: str, org_id: str, storage_key: str):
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
        qdrant_service.delete_by_doc_id(UUID(doc_id), org_uuid)
        
        return {"status": "success", "message": f"Resources deleted for {doc_id}"}
    except PermissionError as exc:
        return {"status": "error", "message": str(exc)}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
