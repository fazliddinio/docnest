"""Search and RAG endpoints."""

import json
import logging
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentUser, OrgViewer
from app.core.database import get_db
from app.models.logs import RAGLog, SearchLog
from app.schemas.common import MetaSchema, SuccessResponse
from app.schemas.search import (
    Citation,
    CitationDocument,
    DocumentInfo,
    RAGFeedbackRequest,
    RAGFeedbackResponse,
    RAGMetadata,
    RAGRequest,
    RAGResponse,
    SearchRequest,
    SearchResponse,
    SearchResult,
)

router = APIRouter()
logger = logging.getLogger(__name__)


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
        filter_params.doc_ids = await filter_doc_ids_for_org(db, org_id, data.filters.doc_ids)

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
        schema_results.append(
            SearchResult(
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
            )
        )

    latency_ms = int((time.time() - start_time) * 1000)

    filters_dict = data.filters.model_dump(mode="json", exclude_none=True) if data.filters else {}

    search_log = SearchLog(
        org_id=org_id,
        user_id=user.id,
        query_text=data.query,
        search_mode=data.mode,
        filters=filters_dict,
        result_count=len(results),
        latency_ms=latency_ms,
        created_at=datetime.now(UTC),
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


async def _log_answer(
    db: AsyncSession,
    *,
    org_id: UUID,
    user_id: UUID,
    question: str,
    answer: str,
    chunk_ids: list[str],
    model: str,
    tokens_in: int | None,
    tokens_out: int | None,
    latency_ms: int,
    trace_id: str | None,
) -> RAGLog:
    """Record a question for usage figures and feedback."""
    rag_log = RAGLog(
        org_id=org_id,
        user_id=user_id,
        question=question,
        answer_text=answer,
        answer_length=len(answer),
        retrieved_chunk_ids=chunk_ids,
        model_used=model,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=latency_ms,
        cost_usd=None,
        feedback_score=None,
        trace_id=trace_id,
        created_at=datetime.now(UTC),
    )
    db.add(rag_log)
    await db.commit()
    return rag_log


@router.post(
    "/organizations/{org_id}/rag/answer",
    response_model=SuccessResponse[RAGResponse],
)
async def rag_answer(
    org_id: UUID,
    data: RAGRequest,
    user: CurrentUser,
    membership: OrgViewer,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[RAGResponse]:
    """Get AI-generated answer using RAG."""
    from app.services.rag import rag_service
    from app.services.rate_limit import check_rate_limit
    from app.services.search_filters import SearchFilterParams
    from app.services.tenant import filter_doc_ids_for_org

    await check_rate_limit(str(user.id), "rag", tier="free")

    start_time = time.time()

    filter_params = SearchFilterParams.from_schema(data.filters)
    if data.filters and data.filters.doc_ids:
        filter_params.doc_ids = await filter_doc_ids_for_org(db, org_id, data.filters.doc_ids)

    history = [m.model_dump() for m in data.conversation_history]

    answer_result = await rag_service.answer(
        question=data.question,
        org_id=org_id,
        db=db,
        max_context_chunks=data.config.max_context_chunks,
        max_tokens=data.config.max_tokens or 1200,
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
        citations.append(
            Citation(
                chunk_id=source.chunk_id,
                document=CitationDocument(
                    id=source.doc_id,
                    filename=source.document_filename,
                ),
                page_number=source.page_number,
                section_heading=source.section_heading,
                snippet=source.text[:200] if source.text else "",
                relevance_score=source.score,
            )
        )

    rag_log = await _log_answer(
        db,
        org_id=org_id,
        user_id=user.id,
        question=data.question,
        answer=answer_result.answer,
        chunk_ids=[str(s.chunk_id) for s in answer_result.sources],
        model=answer_result.model,
        tokens_in=answer_result.tokens_in,
        tokens_out=answer_result.tokens_out,
        latency_ms=latency_ms,
        trace_id=answer_result.trace_id,
    )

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
            trace_id=answer_result.trace_id,
            rag_log_id=rag_log.id,
        ),
        meta=MetaSchema(
            request_id=getattr(request.state, "request_id", None),
            trace_id=answer_result.trace_id,
        ),
    )


@router.post(
    "/organizations/{org_id}/rag/feedback",
    response_model=SuccessResponse[RAGFeedbackResponse],
)
async def rag_feedback(
    org_id: UUID,
    data: RAGFeedbackRequest,
    user: CurrentUser,
    membership: OrgViewer,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SuccessResponse[RAGFeedbackResponse]:
    """Record thumbs up/down feedback tied to trace_id or rag_log_id."""
    from sqlalchemy import select

    if not data.trace_id and not data.rag_log_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "VALIDATION_ERROR", "message": "trace_id or rag_log_id required"},
        )

    stmt = select(RAGLog).where(RAGLog.org_id == org_id)
    if data.rag_log_id:
        stmt = stmt.where(RAGLog.id == data.rag_log_id)
    else:
        stmt = stmt.where(RAGLog.trace_id == data.trace_id)
    stmt = stmt.order_by(RAGLog.created_at.desc()).limit(1)

    result = await db.execute(stmt)
    rag_log = result.scalar_one_or_none()
    if not rag_log:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": "RAG log not found for feedback"},
        )

    rag_log.feedback_score = data.score
    rag_log.feedback_at = datetime.now(UTC)
    rag_log.feedback_comment = data.comment
    if data.trace_id:
        rag_log.trace_id = data.trace_id
    await db.commit()

    return SuccessResponse(
        data=RAGFeedbackResponse(
            rag_log_id=rag_log.id,
            trace_id=rag_log.trace_id,
            feedback_score=data.score,
            recorded_at=rag_log.feedback_at,
        ),
        meta=MetaSchema(
            request_id=getattr(request.state, "request_id", None),
            trace_id=rag_log.trace_id or getattr(request.state, "trace_id", None),
        ),
    )


@router.post("/organizations/{org_id}/rag/answer/stream")
async def rag_answer_stream(
    org_id: UUID,
    data: RAGRequest,
    user: CurrentUser,
    membership: OrgViewer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamingResponse:
    """Stream a validated RAG answer as Server-Sent Events."""
    from app.services.rag import rag_service
    from app.services.rate_limit import check_rate_limit
    from app.services.search_filters import SearchFilterParams
    from app.services.tenant import filter_doc_ids_for_org

    await check_rate_limit(str(user.id), "rag", tier="free")

    filter_params = SearchFilterParams.from_schema(data.filters)
    if data.filters and data.filters.doc_ids:
        filter_params.doc_ids = await filter_doc_ids_for_org(db, org_id, data.filters.doc_ids)

    history = [m.model_dump() for m in data.conversation_history]
    user_id = user.id

    async def event_generator() -> AsyncIterator[str]:
        from app.core.exceptions import DocNestError

        start_time = time.time()
        try:
            async for event in rag_service.answer_stream(
                question=data.question,
                org_id=org_id,
                db=db,
                max_context_chunks=data.config.max_context_chunks,
                max_tokens=data.config.max_tokens or 1200,
                temperature=data.config.temperature,
                model=data.config.model,
                doc_ids=filter_params.doc_ids,
                filters=filter_params,
                conversation_history=history,
            ):
                if event["type"] == "done":
                    try:
                        await _log_answer(
                            db,
                            org_id=org_id,
                            user_id=user_id,
                            question=data.question,
                            answer=event["answer"],
                            chunk_ids=[source["chunk_id"] for source in event["sources"]],
                            model=event["model"],
                            tokens_in=event["tokens_in"],
                            tokens_out=event["tokens_out"],
                            latency_ms=int((time.time() - start_time) * 1000),
                            trace_id=event["trace_id"],
                        )
                    except SQLAlchemyError:
                        # The reader still gets the answer if only the log entry failed.
                        logger.exception("Could not log a streamed answer")
                        await db.rollback()
                yield f"data: {json.dumps(event)}\n\n"
        except DocNestError as exc:
            yield (
                "data: "
                + json.dumps(
                    {
                        "type": "error",
                        "code": exc.code,
                        "detail": exc.message,
                    }
                )
                + "\n\n"
            )
        except Exception:
            logger.exception("RAG stream failed unexpectedly")
            yield (
                "data: "
                + json.dumps(
                    {
                        "type": "error",
                        "code": "INTERNAL_ERROR",
                        "detail": "Unexpected error during answer generation.",
                    }
                )
                + "\n\n"
            )

        latency_ms = int((time.time() - start_time) * 1000)
        yield f"data: {json.dumps({'type': 'latency_ms', 'latency_ms': latency_ms})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
