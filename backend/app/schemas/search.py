"""Search schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.models.document import DocCategory
from app.models.logs import SearchMode
from app.schemas.common import BaseSchema


class ChatMessage(BaseSchema):
    """Single turn in a conversational RAG session."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class DateRange(BaseSchema):
    """Date range filter."""

    start: datetime | None = None
    end: datetime | None = None


class SearchFilters(BaseSchema):
    """Search filter options."""

    doc_ids: list[UUID] | None = None
    categories: list[DocCategory] | None = None
    date_range: DateRange | None = None
    uploaded_by_user_ids: list[UUID] | None = None
    tags: list[str] | None = None
    mime_types: list[str] | None = None


class SearchRequest(BaseSchema):
    """Search request schema."""

    query: str = Field(..., min_length=3, max_length=500)
    mode: SearchMode = Field(default=SearchMode.HYBRID)
    filters: SearchFilters = Field(default_factory=SearchFilters)
    limit: int = Field(default=10, ge=1, le=50)
    include_chunk_text: bool = True


class DocumentInfo(BaseSchema):
    """Document info in search result."""

    id: UUID
    filename: str
    category: str | None


class SearchResult(BaseSchema):
    """Individual search result."""

    chunk_id: UUID
    score: float
    document: DocumentInfo
    page_number: int | None
    section_heading: str | None
    text: str | None
    is_table: bool = False
    highlighted_text: str | None = None


class SearchResponse(BaseSchema):
    """Search response schema."""

    results: list[SearchResult]
    total_results: int
    search_mode: SearchMode
    latency_ms: int


class RAGConfig(BaseSchema):
    """RAG configuration options."""

    max_context_chunks: int = Field(default=5, ge=1, le=20)
    max_tokens: int = Field(default=1200, ge=100, le=2000)
    temperature: float = Field(default=0.2, ge=0, le=1)
    model: str | None = None  # None: OPENAI_CHAT_MODEL


class RAGRequest(BaseSchema):
    """RAG Q&A request schema."""

    question: str = Field(..., min_length=3, max_length=500)
    filters: SearchFilters = Field(default_factory=SearchFilters)
    config: RAGConfig = Field(default_factory=RAGConfig)
    conversation_history: list[ChatMessage] = Field(default_factory=list)


class CitationDocument(BaseSchema):
    """Document info in citation."""

    id: UUID
    filename: str


class Citation(BaseSchema):
    """Source citation for RAG answer."""

    chunk_id: UUID
    document: CitationDocument
    page_number: int | None
    section_heading: str | None
    snippet: str
    relevance_score: float


class RAGMetadata(BaseSchema):
    """RAG response metadata."""

    chunks_retrieved: int
    chunks_used: int
    model: str
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: int
    cost_usd: float | None


class RAGResponse(BaseSchema):
    """RAG Q&A response schema."""

    answer: str
    citations: list[Citation]
    metadata: RAGMetadata
    trace_id: str | None = None
    rag_log_id: UUID | None = None


class RAGFeedbackRequest(BaseSchema):
    """Thumbs up/down feedback for a RAG answer."""

    trace_id: str | None = Field(default=None, max_length=32)
    rag_log_id: UUID | None = None
    score: int = Field(..., ge=-1, le=1, description="1=up, -1=down, 0=neutral")
    comment: str | None = Field(default=None, max_length=2000)


class RAGFeedbackResponse(BaseSchema):
    rag_log_id: UUID
    trace_id: str | None
    feedback_score: int
    recorded_at: datetime
