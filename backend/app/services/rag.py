"""RAG (Retrieval-Augmented Generation) service."""

from dataclasses import dataclass
from uuid import UUID

from openai import AsyncOpenAI

from app.core.config import settings
from app.services.query_rewrite import query_rewrite_service
from app.services.search import search_service, SearchResultItem
from app.services.search_filters import SearchFilterParams

REFUSAL_MESSAGE = (
    "I don't have information on that in your documents. "
    "Try rephrasing your question or uploading relevant files."
)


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


class RAGService:
    """Service for Retrieval-Augmented Generation."""

    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        self.default_model = settings.openai_chat_model

    def _build_context(self, sources: list[SearchResultItem], max_tokens: int = 3000) -> str:
        context_parts = []
        estimated_tokens = 0
        chars_per_token = 4

        for i, source in enumerate(sources):
            source_text = f"[Source {i+1}: {source.document_filename}"
            if source.page_number:
                source_text += f", Page {source.page_number}"
            source_text += f"]\n{source.text}\n"

            estimated_tokens += len(source_text) / chars_per_token
            if estimated_tokens > max_tokens:
                break

            context_parts.append(source_text)

        return "\n".join(context_parts)

    def _build_prompt(self, question: str, context: str) -> str:
        return f"""You are a helpful assistant that answers questions using ONLY the document context below.

Context from documents:
{context}

Question: {question}

Instructions:
- Answer based ONLY on the provided context.
- Cite sources as [Source 1], [Source 2], etc.
- If the context does not contain enough information to answer the question, respond EXACTLY with:
  "{REFUSAL_MESSAGE}"
- Do NOT use outside knowledge or guess.
- Be concise but thorough.

Answer:"""

    def _meets_relevance_threshold(self, sources: list[SearchResultItem]) -> bool:
        if not sources:
            return False
        top_score = max(s.score for s in sources)
        return top_score >= settings.rag_min_relevance_score

    async def answer(
        self,
        question: str,
        org_id: UUID,
        db,
        max_context_chunks: int = 5,
        max_tokens: int = 500,
        temperature: float = 0.2,
        model: str | None = None,
        doc_ids: list[UUID] | None = None,
        filters: SearchFilterParams | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> RAGAnswer:
        model = model or self.default_model

        rewritten = await query_rewrite_service.rewrite(
            question,
            conversation_history,
        )

        sources = await search_service.hybrid_search(
            query=rewritten,
            org_id=org_id,
            limit=max_context_chunks,
            doc_ids=doc_ids,
            db=db,
            filters=filters,
        )

        if not sources or not self._meets_relevance_threshold(sources):
            return RAGAnswer(
                answer=REFUSAL_MESSAGE,
                sources=[],
                chunks_retrieved=len(sources),
                chunks_used=0,
                model=model,
                tokens_in=None,
                tokens_out=None,
                rewritten_query=rewritten if rewritten != question else None,
            )

        used_sources = sources[:max_context_chunks]
        context = self._build_context(used_sources)
        prompt = self._build_prompt(question, context)

        response = await self.client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            temperature=temperature,
        )

        answer_text = response.choices[0].message.content or ""

        return RAGAnswer(
            answer=answer_text,
            sources=used_sources,
            chunks_retrieved=len(sources),
            chunks_used=len(used_sources),
            model=model,
            tokens_in=response.usage.prompt_tokens if response.usage else None,
            tokens_out=response.usage.completion_tokens if response.usage else None,
            rewritten_query=rewritten if rewritten != question else None,
        )


rag_service = RAGService()
