"""Common schema utilities and base classes."""

from datetime import datetime
from typing import Any, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BaseSchema(BaseModel):
    """Base schema with common configuration."""

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        str_strip_whitespace=True,
    )


class TimestampSchema(BaseSchema):
    """Schema with timestamp fields."""

    created_at: datetime
    updated_at: datetime


class MetaSchema(BaseSchema):
    """Response metadata."""

    timestamp: datetime = Field(default_factory=datetime.utcnow)
    request_id: str | None = None
    trace_id: str | None = None


class ErrorDetail(BaseSchema):
    """Error detail information."""

    code: str
    message: str
    details: dict[str, Any] | None = None


T = TypeVar("T")


class SuccessResponse(BaseSchema, Generic[T]):
    """Standard success response envelope."""

    success: bool = True
    data: T
    meta: MetaSchema = Field(default_factory=MetaSchema)


class ErrorResponse(BaseSchema):
    """Standard error response envelope."""

    success: bool = False
    error: ErrorDetail
    meta: MetaSchema = Field(default_factory=MetaSchema)


class PaginatedResponse(BaseSchema, Generic[T]):
    """Paginated list response."""

    items: list[T]
    total: int
    page: int
    page_size: int


class PaginationParams(BaseSchema):
    """Pagination query parameters."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        """Calculate offset for database query."""
        return (self.page - 1) * self.page_size
