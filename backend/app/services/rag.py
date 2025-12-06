"""RAG (Retrieval-Augmented Generation) service."""

from dataclasses import dataclass
from uuid import UUID

from openai import AsyncOpenAI

from app.core.config import settings
from app.models.logs import SearchMode
from app.services.search import search_service, SearchResultItem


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


class RAGService:
    """Service for Retrieval-Augmented Generation."""
    
    def __init__(self):
        """Initialize the RAG service."""
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        self.default_model = settings.openai_chat_model
    
    def _build_context(self, sources: list[SearchResultItem], max_tokens: int = 3000) -> str:
        """Build context from search results.
        
        Args:
            sources: List of search results.
            max_tokens: Maximum context tokens (approximate).
            
        Returns:
            Formatted context string.
        """
        context_parts = []
        estimated_tokens = 0
        chars_per_token = 4  # Rough estimate
        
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
        """Build the RAG prompt.
        
        Args:
            question: User's question.
            context: Document context.
            
        Returns:
            Complete prompt string.
        """
        return f"""You are a helpful assistant that answers questions based on the provided document context.
Use only the information from the context to answer. If the context doesn't contain enough information, say so.
Always cite your sources using [Source N] format.

Context from documents:
{context}

Question: {question}

Instructions:
- Answer based ONLY on the provided context
- Cite sources as [Source 1], [Source 2], etc.
- Be concise but thorough
- If unsure, acknowledge limitations

Answer:"""
    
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
    ) -> RAGAnswer:
        """Generate an answer using RAG.
        
        Args:
            question: User's question.
            org_id: Organization ID.
            db: Database session.
            max_context_chunks: Maximum chunks to retrieve.
            max_tokens: Maximum response tokens.
            temperature: LLM temperature (0-1).
            model: LLM model to use.
            doc_ids: Optional filter by document IDs.
            
        Returns:
            RAGAnswer with the generated answer and sources.
        """
        model = model or self.default_model
        
        # Retrieve relevant chunks using hybrid search
        sources = await search_service.hybrid_search(
            query=question,
            org_id=org_id,
            limit=max_context_chunks * 2,  # Get more, filter later
            doc_ids=doc_ids,
            db=db,
        )
        
        if not sources:
            return RAGAnswer(
                answer="I couldn't find any relevant information in your documents to answer this question.",
                sources=[],
                chunks_retrieved=0,
                chunks_used=0,
                model=model,
                tokens_in=None,
                tokens_out=None,
            )
        
        # Use top chunks for context
        used_sources = sources[:max_context_chunks]
        context = self._build_context(used_sources)
        prompt = self._build_prompt(question, context)
        
        # Generate answer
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
        )


# Singleton instance
rag_service = RAGService()
