"""Search filter parameters shared across vector and keyword retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime
    from uuid import UUID

    from app.models.document import DocCategory


@dataclass
class SearchFilterParams:
    """Normalized metadata filters for retrieval pushdown."""

    doc_ids: list[UUID] | None = None
    categories: list[DocCategory] | None = None
    date_range_start: datetime | None = None
    date_range_end: datetime | None = None
    uploaded_by_user_ids: list[UUID] | None = None
    tags: list[str] | None = None
    mime_types: list[str] | None = None

    def is_active(self) -> bool:
        """True when any filter narrows the search."""
        return any(vars(self).values())

    @classmethod
    def from_schema(cls, filters) -> SearchFilterParams:
        if filters is None:
            return cls()
        date_start = None
        date_end = None
        if filters.date_range:
            date_start = filters.date_range.start
            date_end = filters.date_range.end
        return cls(
            doc_ids=filters.doc_ids,
            categories=filters.categories,
            date_range_start=date_start,
            date_range_end=date_end,
            uploaded_by_user_ids=getattr(filters, "uploaded_by_user_ids", None),
            tags=getattr(filters, "tags", None),
            mime_types=getattr(filters, "mime_types", None),
        )
