"""Logging and audit models."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, Uuid, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class SearchMode(str, enum.Enum):
    """Search mode types."""

    SEMANTIC = "semantic"
    KEYWORD = "keyword"
    HYBRID = "hybrid"


class SearchLog(Base, UUIDPrimaryKeyMixin):
    """Search query logging for analytics."""

    __tablename__ = "search_logs"

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    query_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    search_mode: Mapped[SearchMode] = mapped_column(
        Enum(SearchMode, name="search_mode"),
        nullable=False,
    )
    filters: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    result_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    latency_ms: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<SearchLog org={self.org_id} mode={self.search_mode}>"


class RAGLog(Base, UUIDPrimaryKeyMixin):
    """RAG query logging for analytics and cost tracking."""

    __tablename__ = "rag_logs"

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    question: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    answer_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    answer_length: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    retrieved_chunk_ids: Mapped[list] = mapped_column(
        JSON,  # Was ARRAY(UUID)
        nullable=False,
    )
    model_used: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    tokens_in: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    tokens_out: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    latency_ms: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    cost_usd: Mapped[float | None] = mapped_column(
        nullable=True,
    )
    feedback_score: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    trace_id: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
        index=True,
    )
    feedback_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    feedback_comment: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<RAGLog org={self.org_id}>"


class AuditAction(str, enum.Enum):
    """Audit log action types."""

    USER_CREATED = "user.created"
    USER_UPDATED = "user.updated"
    USER_DELETED = "user.deleted"
    ORG_CREATED = "org.created"
    ORG_UPDATED = "org.updated"
    ORG_DELETED = "org.deleted"
    MEMBER_ADDED = "member.added"
    MEMBER_REMOVED = "member.removed"
    MEMBER_ROLE_CHANGED = "member.role_changed"
    DOCUMENT_UPLOADED = "document.uploaded"
    DOCUMENT_DELETED = "document.deleted"
    INTEGRATION_CONNECTED = "integration.connected"
    INTEGRATION_DISCONNECTED = "integration.disconnected"
    SETTINGS_CHANGED = "settings.changed"
    SECURITY_OUTPUT_BLOCKED = "security.output_blocked"
    SECURITY_INJECTION_DETECTED = "security.injection_detected"
    SECURITY_TOOL_CALL_BLOCKED = "security.tool_call_blocked"


class AuditLog(Base, UUIDPrimaryKeyMixin):
    """Audit log for compliance and security tracking."""

    __tablename__ = "audit_logs"

    org_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[AuditAction] = mapped_column(
        Enum(AuditAction, name="audit_action"),
        nullable=False,
    )
    resource_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        nullable=True,
    )
    changes: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    ip_address: Mapped[str | None] = mapped_column(
        String(45),  # IPv6 max length
        nullable=True,
    )
    user_agent: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<AuditLog action={self.action}>"
