"""Document and related models."""

import enum
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.core.database import Base


class DocStatus(str, enum.Enum):
    """Document processing status."""

    UPLOADED = "uploaded"
    PARSING = "parsing"
    PARSED = "parsed"
    INDEXING = "indexing"
    INDEXED = "indexed"
    FAILED = "failed"


class DocCategory(str, enum.Enum):
    """Document category types."""

    CONTRACT = "contract"
    POLICY = "policy"
    REPORT = "report"
    MANUAL = "manual"
    PRESENTATION = "presentation"
    SPREADSHEET = "spreadsheet"
    OTHER = "other"


class Document(BaseModel, SoftDeleteMixin):
    """Document model for uploaded files."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="check_size_positive"),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id"),
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )
    original_filename: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )
    storage_key: Mapped[str] = mapped_column(
        String(1000),
        nullable=False,
    )
    storage_bucket: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    mime_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )
    page_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    status: Mapped[DocStatus] = mapped_column(
        Enum(DocStatus, name="doc_status"),
        default=DocStatus.UPLOADED,
        nullable=False,
    )
    category: Mapped[DocCategory | None] = mapped_column(
        Enum(DocCategory, name="doc_category"),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    doc_metadata: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )

    # Relationships
    organization: Mapped["Organization"] = relationship(
        "Organization",
        back_populates="documents",
    )
    uploaded_by: Mapped["User"] = relationship("User")
    pages: Mapped[list["DocumentPage"]] = relationship(
        "DocumentPage",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        "DocumentChunk",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    index_jobs: Mapped[list["DocumentIndexJob"]] = relationship(
        "DocumentIndexJob",
        back_populates="document",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Document {self.filename}>"


class DocumentPage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Extracted page content from documents."""

    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("doc_id", "page_number", name="uq_doc_page"),
    )

    doc_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    raw_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    page_metadata: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )

    # Relationships
    document: Mapped["Document"] = relationship(
        "Document",
        back_populates="pages",
    )

    def __repr__(self) -> str:
        return f"<DocumentPage doc={self.doc_id} page={self.page_number}>"


class DocumentChunk(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Chunked text for embedding."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint("chunk_index >= 0", name="check_chunk_index_positive"),
        CheckConstraint("length(text) > 0", name="check_text_not_empty"),
    )

    doc_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    text_tokens: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    section_heading: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
    is_table_chunk: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    chunk_metadata: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    embedding_model: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    # Relationships
    document: Mapped["Document"] = relationship(
        "Document",
        back_populates="chunks",
    )

    def __repr__(self) -> str:
        return f"<DocumentChunk doc={self.doc_id} index={self.chunk_index}>"


class IndexStatus(str, enum.Enum):
    """Document indexing job status."""

    PENDING = "pending"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILED = "failed"


class DocumentIndexJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Document indexing job tracking."""

    __tablename__ = "document_index_jobs"

    doc_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[IndexStatus] = mapped_column(
        Enum(IndexStatus, name="index_status"),
        default=IndexStatus.PENDING,
        nullable=False,
    )
    chunk_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    embedding_model: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    started_at: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )
    completed_at: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    # Relationships
    document: Mapped["Document"] = relationship(
        "Document",
        back_populates="index_jobs",
    )

    def __repr__(self) -> str:
        return f"<DocumentIndexJob doc={self.doc_id} status={self.status}>"


# Import for type hints
from app.models.organization import Organization  # noqa: E402, F401
from app.models.user import User  # noqa: E402, F401
