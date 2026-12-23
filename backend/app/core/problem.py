"""RFC 7807 problem response helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi.responses import JSONResponse

from app.core.tracing import current_trace_id
from app.schemas.problem import ProblemDetail

if TYPE_CHECKING:
    from fastapi import Request


def problem_response(
    request: Request,
    *,
    status: int,
    title: str,
    detail: str,
    code: str | None = None,
    errors: dict[str, str] | None = None,
) -> JSONResponse:
    """Build application/problem+json response with trace_id."""
    body = ProblemDetail(
        type="about:blank",
        title=title,
        status=status,
        detail=detail,
        instance=str(request.url.path),
        code=code,
        trace_id=getattr(request.state, "trace_id", None) or current_trace_id(),
        errors=errors,
    )
    return JSONResponse(
        status_code=status,
        content=body.model_dump(mode="json", exclude_none=True),
        media_type="application/problem+json",
    )
