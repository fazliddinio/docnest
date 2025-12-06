"""Document schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.models.document import DocCategory, DocStatus
from app.schemas.common import BaseSchema, TimestampSchema


class UploadedByResponse(BaseSchema):
    """User info for document uploader."""

    id: UUID
    name: str | None
    email: str | None = None


class DocumentResponse(TimestampSchema):
    """Document response schema."""

    id: UUID
    filename: str
    original_filename: str
    size_bytes: int
    page_count: int | None
    status: DocStatus
    category: DocCategory | None
    mime_type: str
    uploaded_by: UploadedByResponse | None = None
    error_message: str | None = None


class DocumentListItem(BaseSchema):
    """Document list item schema."""

    id: UUID
    filename: str
    size_bytes: int
    page_count: int | None
    status: DocStatus
    category: DocCategory | None
    uploaded_by: UploadedByResponse | None = None
    created_at: datetime
    indexed_at: datetime | None = None


class ProcessingEvent(BaseSchema):
    """Document processing timeline event."""

    status: str
    timestamp: datetime
    chunk_count: int | None = None


class ContentPreview(BaseSchema):
    """Document content preview."""

    first_page_text: str | None
    page_count: int


class DocumentDetail(DocumentResponse):
    """Detailed document response."""

    metadata: dict = {}
    processing_timeline: list[ProcessingEvent] = []
    content_preview: ContentPreview | None = None


class DocumentFilters(BaseSchema):
    """Document list filters."""

    status: DocStatus | None = None
    category: DocCategory | None = None
    search: str | None = Field(default=None, max_length=200)


class ReindexResponse(BaseSchema):
    """Document reindex response."""

    job_id: UUID
    status: str = "queued"
    message: str = "Document reindexing has been queued"


class DeleteResponse(BaseSchema):
    """Document deletion response."""

    id: UUID
    deleted_at: datetime
