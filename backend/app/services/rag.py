"""RAG (Retrieval-Augmented Generation) service."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import httpx
from openai import AsyncOpenAI
from pydantic import ValidationError

from app.core.config import settings
from app.core.exceptions import ExternalServiceError
from app.core.logging import get_logger
from app.core.tracing import async_span, current_trace_id
from app.schemas.rag_output import RAGGenerationOutput
from app.services.citations import (
    format_citation,
    sources_for_citations,
    validate_citations,
)
from app.services.context_budget import ContextBudgeter
from app.services.injection_defense import sanitize_document_text, scan_llm_output
from app.services.llm_cache import get_cached_rag_response, set_cached_rag_response
from app.services.monitoring import monitoring_service
from app.services.prompts import (
    REFUSAL_MESSAGE,
    build_rag_retry_user_message,
    build_rag_system_prompt,
    build_rag_user_message,
    rag_model_name,
)
from app.services.query_rewrite import query_rewrite_service
from app.services.search import SearchResultItem, search_service

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from uuid import UUID

    from openai.types.chat import ChatCompletionMessageParam

    from app.services.search_filters import SearchFilterParams

logger = get_logger("rag")


# Reported instead of a model name when the answer was produced without calling one.
NO_MODEL = "no model"


@dataclass
class RAGAnswer:
    """RAG-generated answer with sources."""

    answer: str
    sources: list[SearchResultItem]
    chunks_retrieved: int
    chunks_used: int
    model: str
    tokens_in: int | None
    tokens_out: int | None
    rewritten_query: str | None = None
    citations: list[str] = field(default_factory=list)
    refused: bool = False
    security_flags: list[str] = field(default_factory=list)
    trace_id: str | None = None


class RAGService:
    """Service for Retrieval-Augmented Generation."""

    def __init__(self):
        limits = httpx.Limits(
            max_connections=settings.openai_max_connections,
            max_keepalive_connections=min(settings.openai_max_connections, 20),
        )
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            max_retries=settings.openai_max_retries,
            timeout=settings.openai_timeout_seconds,
            http_client=httpx.AsyncClient(limits=limits),
        )
        self.default_model = settings.openai_chat_model
        self.budgeter = ContextBudgeter()

    def _meets_relevance_threshold(self, sources: list[SearchResultItem]) -> bool:
        if not sources:
            return False
        top_score = max(s.score for s in sources)
        return top_score >= settings.rag_min_relevance_score

    def _refusal(
        self,
        *,
        chunks_retrieved: int,
        rewritten: str,
        question: str,
    ) -> RAGAnswer:
        return RAGAnswer(
            answer=REFUSAL_MESSAGE,
            sources=[],
            chunks_retrieved=chunks_retrieved,
            chunks_used=0,
            model=NO_MODEL,
            tokens_in=None,
            tokens_out=None,
            rewritten_query=rewritten if rewritten != question else None,
            citations=[],
            refused=True,
        )

    async def _generate_validated(
        self,
        *,
        question: str,
        context_xml: str,
        sources: list[SearchResultItem],
        model: str,
        max_tokens: int,
        temperature: float,
        db=None,
        org_id: UUID | None = None,
        user_id: UUID | None = None,
    ) -> tuple[RAGGenerationOutput, int, int]:
        system_prompt = build_rag_system_prompt()
        messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": build_rag_user_message(question, context_xml),
            },
        ]

        tokens_in = 0
        tokens_out = 0
        last_error = "unknown validation failure"
        llm_succeeded_once = False
        last_llm_exception: Exception | None = None

        async with async_span("rag.cache_lookup", org_id=str(org_id) if org_id else None):
            cached = await get_cached_rag_response(question, context_xml, model)
        if cached:
            monitoring_service.record_rag_cache_hit()
            parsed = RAGGenerationOutput.model_validate(cached)
            return parsed, 0, 0

        for _attempt in range(settings.rag_max_generation_retries + 1):
            try:
                response = await self.client.chat.completions.create(
                    model=model,
                    messages=messages,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    response_format={"type": "json_object"},
                )
                llm_succeeded_once = True
            except Exception as exc:
                last_llm_exception = exc
                last_error = f"LLM API error: {exc}"
                logger.warning("RAG LLM call failed: %s", exc)
                continue
            tokens_in += response.usage.prompt_tokens if response.usage else 0
            tokens_out += response.usage.completion_tokens if response.usage else 0
            message = response.choices[0].message

            tool_calls = getattr(message, "tool_calls", None)
            if isinstance(tool_calls, list) and tool_calls:
                last_error = "model attempted tool call (disabled)"
                if db is not None:
                    from app.services.audit import audit_service

                    await audit_service.log_security_event(
                        db,
                        event="tool_call_blocked",
                        org_id=org_id,
                        user_id=user_id,
                        details={"model": model},
                    )
                messages.append(
                    {
                        "role": "assistant",
                        "content": message.content or "{}",
                    }
                )
                messages.append(
                    {
                        "role": "user",
                        "content": build_rag_retry_user_message(last_error),
                    }
                )
                continue

            raw = message.content or "{}"

            try:
                parsed = RAGGenerationOutput.model_validate_json(raw)
            except (ValidationError, ValueError) as exc:
                last_error = f"JSON schema error: {exc}"
                messages.append({"role": "assistant", "content": raw})
                messages.append(
                    {
                        "role": "user",
                        "content": build_rag_retry_user_message(last_error),
                    }
                )
                continue

            valid, err = validate_citations(
                parsed.answer,
                parsed.citations,
                sources,
                refused=parsed.refused,
            )
            if valid:
                scan = scan_llm_output(
                    parsed.answer,
                    user_question=question,
                )
                if scan.blocked:
                    logger.warning("RAG output blocked by injection filter: %s", scan.flags)
                    if db is not None and org_id is not None:
                        from app.services.audit import audit_service

                        await audit_service.log_security_event(
                            db,
                            event="output_blocked",
                            org_id=org_id,
                            details={"flags": scan.flags},
                        )
                    last_error = f"output blocked: {', '.join(scan.flags)}"
                    messages.append({"role": "assistant", "content": parsed.model_dump_json()})
                    messages.append(
                        {
                            "role": "user",
                            "content": build_rag_retry_user_message(last_error),
                        }
                    )
                    continue
                await set_cached_rag_response(
                    question,
                    context_xml,
                    model,
                    parsed.model_dump(),
                )
                monitoring_service.record_llm_usage(
                    endpoint="rag_generate",
                    org_id=org_id,
                    model=model,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                )
                return parsed, tokens_in, tokens_out

            last_error = err
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": build_rag_retry_user_message(err)})

        # If we never got a successful LLM response, surface a real error instead
        # of pretending the model refused — these are distinct failure modes for the user.
        if not llm_succeeded_once:
            logger.error("RAG LLM call failed on every attempt: %s", last_error)
            raise ExternalServiceError(
                "AI service is unavailable. Please try again shortly.",
                details={"reason": str(last_llm_exception or last_error)[:300]},
            )

        logger.warning("RAG generation failed validation after retries: %s", last_error)
        return (
            RAGGenerationOutput(
                answer=REFUSAL_MESSAGE,
                citations=[],
                refused=True,
            ),
            tokens_in,
            tokens_out,
        )

    async def answer(
        self,
        question: str,
        org_id: UUID,
        db,
        max_context_chunks: int = 5,
        max_tokens: int = 1200,
        temperature: float = 0.2,
        model: str | None = None,
        doc_ids: list[UUID] | None = None,
        filters: SearchFilterParams | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> RAGAnswer:
        model = rag_model_name(model)
        trace_id = current_trace_id()

        async with async_span("rag.answer", org_id=str(org_id)):
            rewritten = await query_rewrite_service.rewrite(
                question,
                conversation_history,
            )

            async with async_span("rag.retrieve", org_id=str(org_id)):
                sources = await search_service.hybrid_search(
                    query=rewritten,
                    org_id=org_id,
                    limit=max(settings.search_rerank_output_k, max_context_chunks),
                    doc_ids=doc_ids,
                    db=db,
                    filters=filters,
                )

            if not sources or not self._meets_relevance_threshold(sources):
                result = self._refusal(
                    chunks_retrieved=len(sources),
                    rewritten=rewritten,
                    question=question,
                )
                result.trace_id = trace_id
                return result

            used_sources = self.budgeter.select_chunks(
                sources,
                max_chunks=max_context_chunks,
            )
            from dataclasses import replace

            sanitized_sources: list[SearchResultItem] = []
            injection_flags: list[str] = []
            for src in used_sources:
                cleaned = sanitize_document_text(src.text)
                injection_flags.extend(cleaned.flags)
                sanitized_sources.append(replace(src, text=cleaned.text))
            used_sources = sanitized_sources

            if injection_flags and db is not None:
                from app.services.audit import audit_service

                await audit_service.log_security_event(
                    db,
                    event="injection_detected",
                    org_id=org_id,
                    details={"flags": list(set(injection_flags))[:20]},
                )

            context_xml = self.budgeter.build_context_xml(used_sources)

            if not settings.openai_api_key:
                top = [s for s in used_sources if s.score >= settings.rag_min_relevance_score][:3]
                parts = [f"{s.text} {format_citation(s.doc_id, s.chunk_id)}" for s in top]
                answer_text = "\n\n".join(parts)
                scan = scan_llm_output(answer_text, user_question=question)
                if scan.blocked:
                    result = self._refusal(
                        chunks_retrieved=len(sources),
                        rewritten=rewritten,
                        question=question,
                    )
                    result.trace_id = trace_id
                    return result
                refs = [f"{s.doc_id}:{s.chunk_id}" for s in top]
                return RAGAnswer(
                    answer=answer_text,
                    sources=top,
                    chunks_retrieved=len(sources),
                    chunks_used=len(top),
                    model=NO_MODEL,
                    tokens_in=None,
                    tokens_out=None,
                    rewritten_query=rewritten if rewritten != question else None,
                    citations=refs,
                    refused=False,
                    trace_id=trace_id,
                )

            async with async_span("rag.generate", org_id=str(org_id)):
                parsed, tokens_in, tokens_out = await self._generate_validated(
                    question=question,
                    context_xml=context_xml,
                    sources=used_sources,
                    model=model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    org_id=org_id,
                    db=db,
                )

            cited_sources = sources_for_citations(
                parsed.answer,
                parsed.citations,
                used_sources,
            )

            return RAGAnswer(
                answer=parsed.answer,
                sources=cited_sources or used_sources[:max_context_chunks],
                chunks_retrieved=len(sources),
                chunks_used=len(used_sources),
                model=model,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                rewritten_query=rewritten if rewritten != question else None,
                citations=parsed.citations,
                refused=parsed.refused,
                trace_id=trace_id,
            )

    async def answer_stream(
        self,
        question: str,
        org_id: UUID,
        db,
        max_context_chunks: int = 5,
        max_tokens: int = 1200,
        temperature: float = 0.2,
        model: str | None = None,
        doc_ids: list[UUID] | None = None,
        filters: SearchFilterParams | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Stream validated RAG answer as SSE-friendly event dicts."""
        result = await self.answer(
            question=question,
            org_id=org_id,
            db=db,
            max_context_chunks=max_context_chunks,
            max_tokens=max_tokens,
            temperature=temperature,
            model=model,
            doc_ids=doc_ids,
            filters=filters,
            conversation_history=conversation_history,
        )

        yield {
            "type": "metadata",
            "chunks_retrieved": result.chunks_retrieved,
            "chunks_used": result.chunks_used,
            "rewritten_query": result.rewritten_query,
            "refused": result.refused,
        }

        chunk_size = 24
        text = result.answer
        for i in range(0, len(text), chunk_size):
            yield {"type": "token", "content": text[i : i + chunk_size]}

        yield {
            "type": "done",
            "answer": result.answer,
            "citations": result.citations,
            "sources": [
                {
                    "chunk_id": str(s.chunk_id),
                    "doc_id": str(s.doc_id),
                    "filename": s.document_filename,
                    "page_number": s.page_number,
                    "section_heading": s.section_heading,
                    "snippet": s.text[:200],
                    "score": s.score,
                }
                for s in result.sources
            ],
            "model": result.model,
            "tokens_in": result.tokens_in,
            "tokens_out": result.tokens_out,
            "trace_id": result.trace_id,
        }


rag_service = RAGService()
