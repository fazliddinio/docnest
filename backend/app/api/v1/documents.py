"""Document management endpoints."""

import uuid as uuid_module
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, OrgAdmin, OrgMember, OrgViewer
from app.core.config import settings
from app.core.database import get_db
from app.models.document import DocCategory, DocStatus, Document, DocumentIndexJob
from app.models.user import User
from app.schemas.common import PaginatedResponse, PaginationParams, SuccessResponse
from app.schemas.document import (
    ContentPreview,
    DeleteResponse,
    DocumentDetail,
    DocumentFilters,
    DocumentListItem,
    DocumentResponse,
    ProcessingEvent,
    ReindexResponse,
    UploadedByResponse,
)

router = APIRouter()


@router.post(
    "/organizations/{org_id}/documents",
    response_model=SuccessResponse[DocumentResponse],
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    org_id: UUID,
    user: CurrentUser,
    membership: OrgMember,
    db: Annotated[AsyncSession, Depends(get_db)],
    file: UploadFile = File(...),
    category: DocCategory | None = Form(None),
) -> SuccessResponse[DocumentResponse]:
    """Upload a new document.
    
    Supports PDF, DOCX, PPTX, XLSX, and TXT files.
    The document will be parsed and indexed asynchronously.
    """
    # Validate MIME type
    if file.content_type not in settings.allowed_mime_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "VALIDATION_ERROR",
                "message": f"File type {file.content_type} not allowed",
            },
        )
    
    # Read file content
    content = await file.read()
    file_size = len(content)
    
    # Validate file size
    if file_size > settings.max_file_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "VALIDATION_ERROR",
                "message": f"File size {file_size} exceeds limit of {settings.max_file_size_mb}MB",
            },
        )
    
    # Generate storage key
    doc_id = uuid_module.uuid4()
    original_filename = file.filename or "document"
    safe_filename = "".join(
        c for c in original_filename if c.isalnum() or c in "._-"
    )[:200]
    storage_key = f"{org_id}/{doc_id}/{safe_filename}"
    
    # Upload to S3 (run in threadpool to avoid blocking event loop)
    from fastapi.concurrency import run_in_threadpool
    from app.services.storage import storage_service
    
    try:
        await run_in_threadpool(
            storage_service.upload_file,
            file_content=content,
            storage_key=storage_key,
            content_type=file.content_type or "application/octet-stream",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "STORAGE_ERROR",
                "message": f"Failed to upload file to storage: {str(e)}",
            },
        )
    
    # Create document record
    document = Document(
        id=doc_id,
        org_id=org_id,
        uploaded_by_user_id=user.id,
        filename=safe_filename,
        original_filename=original_filename,
        storage_key=storage_key,
        storage_bucket=settings.s3_bucket,
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=file_size,
        status=DocStatus.UPLOADED,
        category=category,
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)
    
    # Log audit event
    from app.services.audit import audit_service
    await audit_service.log_document_uploaded(
        db=db,
        doc_id=document.id,
        user_id=user.id,
        org_id=org_id,
        filename=original_filename,
    )
    await db.commit()
    
    # Enqueue parsing task
    try:
        from app.tasks.document_tasks import parse_document_task
        parse_document_task.delay(str(doc_id))
    except Exception as e:
        # Log error but don't fail request (user can reprocess later)
        import logging
        logging.error(f"Failed to enqueue parse task for doc {doc_id}: {e}")
    
    return SuccessResponse(
        data=DocumentResponse(
            id=document.id,
            filename=document.filename,
            original_filename=document.original_filename,
            size_bytes=document.size_bytes,
            page_count=document.page_count,
            status=document.status,
            category=document.category,
            mime_type=document.mime_type,
            uploaded_by=UploadedByResponse(
                id=user.id,
                name=user.name,
                email=user.email,
            ),
            created_at=document.created_at,
            updated_at=document.updated_at,
        )
    )


@router.get(
    "/organizations/{org_id}/documents",
    response_model=SuccessResponse[PaginatedResponse[DocumentListItem]],
)
async def list_documents(
    org_id: UUID,
    membership: OrgViewer,
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = 1,
    page_size: int = 20,
    status_filter: DocStatus | None = None,
    category: DocCategory | None = None,
    search: str | None = None,
) -> SuccessResponse[PaginatedResponse[DocumentListItem]]:
    """List documents in the organization."""
    # Build query
    query = (
        select(Document)
        .options(selectinload(Document.uploaded_by))
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    
    if status_filter:
        query = query.where(Document.status == status_filter)
    if category:
        query = query.where(Document.category == category)
    if search:
        query = query.where(Document.filename.ilike(f"%{search}%"))
    
    # Get total count
    count_query = (
        select(func.count(Document.id))
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    if status_filter:
        count_query = count_query.where(Document.status == status_filter)
    if category:
        count_query = count_query.where(Document.category == category)
    if search:
        count_query = count_query.where(Document.filename.ilike(f"%{search}%"))
    
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0
    
    # Apply pagination
    offset = (page - 1) * page_size
    query = query.order_by(Document.created_at.desc()).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    documents = result.scalars().all()
    
    items = []
    for doc in documents:
        # Get indexed_at from latest successful index job
        job_result = await db.execute(
            select(DocumentIndexJob.completed_at)
            .where(DocumentIndexJob.doc_id == doc.id)
            .where(DocumentIndexJob.status == "success")
            .order_by(DocumentIndexJob.created_at.desc())
            .limit(1)
        )
        indexed_at = job_result.scalar()
        
        items.append(DocumentListItem(
            id=doc.id,
            filename=doc.filename,
            size_bytes=doc.size_bytes,
            page_count=doc.page_count,
            status=doc.status,
            category=doc.category,
            uploaded_by=UploadedByResponse(
                id=doc.uploaded_by.id,
                name=doc.uploaded_by.name,
            ) if doc.uploaded_by else None,
            created_at=doc.created_at,
            indexed_at=datetime.fromisoformat(indexed_at) if indexed_at else None,
        ))
    
    return SuccessResponse(
        data=PaginatedResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )
    )


@router.get(
    "/organizations/{org_id}/documents/{doc_id}",
    response_model=SuccessResponse[DocumentDetail],
)
async def get_document(
    org_id: UUID,
    doc_id: UUID,
    membership: OrgViewer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[DocumentDetail]:
    """Get document details."""
    result = await db.execute(
        select(Document)
        .options(selectinload(Document.uploaded_by))
        .options(selectinload(Document.pages))
        .options(selectinload(Document.index_jobs))
        .where(Document.id == doc_id)
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Document not found"},
        )
    
    # Build processing timeline
    timeline = [
        ProcessingEvent(
            status="uploaded",
            timestamp=document.created_at,
        )
    ]
    
    for job in sorted(document.index_jobs, key=lambda j: j.created_at):
        if job.started_at:
            timeline.append(ProcessingEvent(
                status="indexing",
                timestamp=datetime.fromisoformat(job.started_at),
            ))
        if job.completed_at and job.status.value == "success":
            timeline.append(ProcessingEvent(
                status="indexed",
                timestamp=datetime.fromisoformat(job.completed_at),
                chunk_count=job.chunk_count,
            ))
    
    # Get content preview from first page
    content_preview = None
    if document.pages:
        first_page = min(document.pages, key=lambda p: p.page_number)
        content_preview = ContentPreview(
            first_page_text=first_page.raw_text[:500] if first_page.raw_text else None,
            page_count=document.page_count or len(document.pages),
        )
    
    return SuccessResponse(
        data=DocumentDetail(
            id=document.id,
            filename=document.filename,
            original_filename=document.original_filename,
            size_bytes=document.size_bytes,
            page_count=document.page_count,
            status=document.status,
            category=document.category,
            mime_type=document.mime_type,
            error_message=document.error_message,
            metadata=document.doc_metadata,
            uploaded_by=UploadedByResponse(
                id=document.uploaded_by.id,
                name=document.uploaded_by.name,
                email=document.uploaded_by.email,
            ) if document.uploaded_by else None,
            processing_timeline=timeline,
            content_preview=content_preview,
            created_at=document.created_at,
            updated_at=document.updated_at,
        )
    )


@router.delete(
    "/organizations/{org_id}/documents/{doc_id}",
    response_model=SuccessResponse[DeleteResponse],
)
async def delete_document(
    org_id: UUID,
    doc_id: UUID,
    membership: OrgAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[DeleteResponse]:
    """Soft delete a document."""
    result = await db.execute(
        select(Document)
        .where(Document.id == doc_id)
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Document not found"},
        )
    
    # Soft delete
    document.deleted_at = datetime.now(timezone.utc)
    await db.commit()
    
    # Trigger cleanup task
    try:
        from app.tasks.document_tasks import delete_document_resources_task
        delete_document_resources_task.delay(str(doc_id), document.storage_key)
    except Exception as e:
        import logging
        logging.error(f"Failed to enqueue cleanup task for doc {doc_id}: {e}")
    
    return SuccessResponse(
        data=DeleteResponse(
            id=document.id,
            deleted_at=document.deleted_at,
        )
    )


@router.post(
    "/organizations/{org_id}/documents/{doc_id}/reindex",
    response_model=SuccessResponse[ReindexResponse],
    status_code=status.HTTP_202_ACCEPTED,
)
async def reindex_document(
    org_id: UUID,
    doc_id: UUID,
    membership: OrgAdmin,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[ReindexResponse]:
    """Reindex a document."""
    result = await db.execute(
        select(Document)
        .where(Document.id == doc_id)
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Document not found"},
        )
    
    if document.status not in (DocStatus.PARSED, DocStatus.INDEXED, DocStatus.FAILED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "VALIDATION_ERROR",
                "message": f"Cannot reindex document in {document.status.value} status",
            },
        )
    
    # Create new index job
    job = DocumentIndexJob(
        doc_id=document.id,
        org_id=org_id,
    )
    db.add(job)
    await db.commit()
    
    # Trigger reindex task
    try:
        from app.tasks.document_tasks import index_document_task
        index_document_task.delay(str(doc_id), reindex=True)
    except Exception as e:
        import logging
        logging.error(f"Failed to enqueue reindex task for doc {doc_id}: {e}")
    
    return SuccessResponse(
        data=ReindexResponse(
            job_id=job.id,
            status="queued",
            message="Document reindexing has been queued",
        )
    )


@router.post(
    "/organizations/{org_id}/documents/{doc_id}/process",
    response_model=SuccessResponse[DocumentResponse],
)
async def process_document_sync(
    org_id: UUID,
    doc_id: UUID,
    membership: OrgMember,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[DocumentResponse]:
    """Process a document synchronously (parse and index).
    
    This endpoint processes documents directly without Celery workers.
    Use this when Celery is not available.
    """
    from datetime import timezone
    from app.core.config import settings
    from app.models.document import DocumentPage, DocumentChunk, DocumentIndexJob, IndexStatus
    from app.services.storage import storage_service
    from app.services.parsing import ParserFactory
    from app.services.chunking import chunking_service
    from app.services.embeddings import embeddings_service
    from app.services.qdrant import qdrant_service
    from fastapi.concurrency import run_in_threadpool
    
    result = await db.execute(
        select(Document)
        .options(selectinload(Document.uploaded_by))
        .where(Document.id == doc_id)
        .where(Document.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    document = result.scalar_one_or_none()
    
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "Document not found"},
        )
    
    # Step 1: Parse the document
    try:
        document.status = DocStatus.PARSING
        await db.commit()
        
        # Download file
        content = await run_in_threadpool(
            storage_service.download_file,
            document.storage_key,
        )
        
        # Parse document
        parsed = await run_in_threadpool(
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
        
        document.status = DocStatus.PARSED
        document.page_count = parsed.page_count
        document.doc_metadata = {**(document.doc_metadata or {}), **parsed.metadata}
        await db.commit()
        
    except Exception as e:
        document.status = DocStatus.FAILED
        document.error_message = f"Parsing failed: {str(e)}"
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "PARSING_ERROR", "message": str(e)},
        )
    
    # Step 2: Index the document (optional - requires Redis, OpenAI, Qdrant)
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        document.status = DocStatus.INDEXING
        await db.commit()
        
        # Create index job
        job = DocumentIndexJob(
            doc_id=document.id,
            org_id=document.org_id,
            status=IndexStatus.PROCESSING,
            embedding_model=settings.openai_embedding_model,
            started_at=datetime.now(timezone.utc).isoformat(),
        )
        db.add(job)
        await db.commit()
        
        # Load pages
        page_result = await db.execute(
            select(DocumentPage)
            .where(DocumentPage.doc_id == document.id)
            .order_by(DocumentPage.page_number)
        )
        pages = page_result.scalars().all()
        
        if not pages:
            raise ValueError("No pages found after parsing")
        
        # Chunk pages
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
        
        await db.flush()
        
        # Generate embeddings
        logger.info(f"Generating embeddings for {len(chunks)} chunks...")
        chunk_texts = [c.text for c in chunks]
        embeddings = await embeddings_service.embed_texts(chunk_texts)
        logger.info("Embeddings generated successfully")
        
        # Ensure Qdrant collection exists
        logger.info("Creating Qdrant collection...")
        await run_in_threadpool(qdrant_service.ensure_collection)
        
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
        
        logger.info("Upserting vectors to Qdrant...")
        await run_in_threadpool(
            qdrant_service.upsert_vectors,
            chunk_ids,
            embeddings,
            payloads,
        )
        
        # Update job and document
        job.status = IndexStatus.SUCCESS
        job.chunk_count = len(chunks)
        job.completed_at = datetime.now(timezone.utc).isoformat()
        document.status = DocStatus.INDEXED
        
        await db.commit()
        await db.refresh(document)
        logger.info(f"Document {doc_id} indexed successfully with {len(chunks)} chunks")
        
    except Exception as e:
        logger.error(f"Indexing failed for document {doc_id}: {e}")
        # Don't fail completely - just mark as parsed (not indexed)
        document.status = DocStatus.PARSED
        document.error_message = f"Indexing skipped: {str(e)}"
        await db.commit()
        await db.refresh(document)
    
    return SuccessResponse(
        data=DocumentResponse(
            id=document.id,
            filename=document.filename,
            original_filename=document.original_filename,
            size_bytes=document.size_bytes,
            page_count=document.page_count,
            status=document.status,
            category=document.category,
            mime_type=document.mime_type,
            uploaded_by=UploadedByResponse(
                id=document.uploaded_by.id,
                name=document.uploaded_by.name,
                email=document.uploaded_by.email,
            ) if document.uploaded_by else None,
            created_at=document.created_at,
            updated_at=document.updated_at,
        )
    )
