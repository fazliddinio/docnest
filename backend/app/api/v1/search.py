"""Search and RAG endpoints."""

import time
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, OrgViewer
from app.core.database import get_db
from app.models.document import Document, DocumentChunk
from app.models.logs import RAGLog, SearchLog, SearchMode
from app.schemas.common import SuccessResponse
from app.schemas.search import (
    Citation,
    CitationDocument,
    DocumentInfo,
    RAGConfig,
    RAGMetadata,
    RAGRequest,
    RAGResponse,
    SearchRequest,
    SearchResponse,
    SearchResult,
)

router = APIRouter()


@router.post(
    "/organizations/{org_id}/search",
    response_model=SuccessResponse[SearchResponse],
)
async def search_documents(
    org_id: UUID,
    data: SearchRequest,
    user: CurrentUser,
    membership: OrgViewer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[SearchResponse]:
    """Search documents."""
    from app.services.search import search_service
    from app.services.search_filters import SearchFilterParams
    from app.services.tenant import filter_doc_ids_for_org

    start_time = time.time()

    filter_params = SearchFilterParams.from_schema(data.filters)
    if data.filters and data.filters.doc_ids:
        filter_params.doc_ids = await filter_doc_ids_for_org(
            db, org_id, data.filters.doc_ids
        )

    results = await search_service.search(
        query=data.query,
        org_id=org_id,
        mode=data.mode,
        limit=data.limit,
        doc_ids=filter_params.doc_ids,
        db=db,
        filters=filter_params,
    )
    
    # Transform to schema
    schema_results = []
    for r in results:
        schema_results.append(SearchResult(
            chunk_id=r.chunk_id,
            score=r.score,
            document=DocumentInfo(
                id=r.doc_id,
                filename=r.document_filename,
                category=r.document_category,
            ),
            page_number=r.page_number,
            section_heading=r.section_heading,
            text=r.text[:500] if data.include_chunk_text else None,  # Snippet
            is_table=r.is_table,
            highlighted_text=None,
        ))
    
    latency_ms = int((time.time() - start_time) * 1000)
    
    # Log search - ensure filters are JSON serializable
    filters_dict = {}
    if data.filters:
        filters_dump = data.filters.model_dump()
        if filters_dump.get("doc_ids"):
            filters_dump["doc_ids"] = [str(d) for d in filters_dump["doc_ids"]]
        filters_dict = filters_dump
    
    search_log = SearchLog(
        org_id=org_id,
        user_id=user.id,
        query_text=data.query,
        search_mode=data.mode,
        filters=filters_dict,
        result_count=len(results),
        latency_ms=latency_ms,
        created_at=datetime.now(timezone.utc),
    )
    db.add(search_log)
    await db.commit()
    
    return SuccessResponse(
        data=SearchResponse(
            results=schema_results,
            total_results=len(schema_results),
            search_mode=data.mode,
            latency_ms=latency_ms,
        )
    )


@router.post(
    "/organizations/{org_id}/rag/answer",
    response_model=SuccessResponse[RAGResponse],
)
async def rag_answer(
    org_id: UUID,
    data: RAGRequest,
    user: CurrentUser,
    membership: OrgViewer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[RAGResponse]:
    """Get AI-generated answer using RAG."""
    from app.services.rag import rag_service
    from app.services.search_filters import SearchFilterParams
    from app.services.tenant import filter_doc_ids_for_org

    start_time = time.time()

    filter_params = SearchFilterParams.from_schema(data.filters)
    if data.filters and data.filters.doc_ids:
        filter_params.doc_ids = await filter_doc_ids_for_org(
            db, org_id, data.filters.doc_ids
        )

    history = [m.model_dump() for m in data.conversation_history]

    answer_result = await rag_service.answer(
        question=data.question,
        org_id=org_id,
        db=db,
        max_context_chunks=data.config.max_context_chunks,
        max_tokens=data.config.max_tokens or 500,
        temperature=data.config.temperature,
        model=data.config.model,
        doc_ids=filter_params.doc_ids,
        filters=filter_params,
        conversation_history=history,
    )
    
    latency_ms = int((time.time() - start_time) * 1000)
    
    # Build citations
    citations = []
    for source in answer_result.sources:
        citations.append(Citation(
            chunk_id=source.chunk_id,
            document=CitationDocument(
                id=source.doc_id,
                filename=source.document_filename,
            ),
            page_number=source.page_number,
            section_heading=source.section_heading,
            snippet=source.text[:200] if source.text else "",
            relevance_score=source.score,
        ))
    
    # Log RAG query for analytics and cost tracking
    rag_log = RAGLog(
        org_id=org_id,
        user_id=user.id,
        question=data.question,
        answer_text=answer_result.answer,
        answer_length=len(answer_result.answer) if answer_result.answer else 0,
        retrieved_chunk_ids=[str(s.chunk_id) for s in answer_result.sources],
        model_used=answer_result.model,
        tokens_in=answer_result.tokens_in,
        tokens_out=answer_result.tokens_out,
        latency_ms=latency_ms,
        cost_usd=None,  # Calculated separately
        feedback_score=None,
        created_at=datetime.now(timezone.utc),
    )
    db.add(rag_log)
    await db.commit()
    
    return SuccessResponse(
        data=RAGResponse(
            answer=answer_result.answer,
            citations=citations,
            metadata=RAGMetadata(
                chunks_retrieved=answer_result.chunks_retrieved,
                chunks_used=answer_result.chunks_used,
                model=answer_result.model,
                tokens_in=answer_result.tokens_in,
                tokens_out=answer_result.tokens_out,
                latency_ms=latency_ms,
                cost_usd=None,
            ),
        )
    )
