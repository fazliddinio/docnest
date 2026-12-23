"""RFC 7807 Problem Details for HTTP APIs."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from app.schemas.common import BaseSchema


class ProblemDetail(BaseSchema):
    """application/problem+json response body."""

    type: str = Field(default="about:blank")
    title: str
    status: int
    detail: str
    instance: str | None = None
    code: str | None = None
    trace_id: str | None = None
    errors: dict[str, Any] | None = None
