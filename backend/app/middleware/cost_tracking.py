"""Middleware for per-request LLM cost attribution."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING
from uuid import UUID

from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.services.monitoring import monitoring_service

if TYPE_CHECKING:
    from starlette.requests import Request
    from starlette.responses import Response

_ORG_PATH = re.compile(r"/organizations/([0-9a-f-]{36})")


class CostTrackingMiddleware(BaseHTTPMiddleware):
    """Attach org_id to request state and flush LLM usage recorded during the request."""

    async def dispatch(self, request: Request, call_next) -> Response:
        if not settings.metrics_cost_tracking_enabled:
            return await call_next(request)

        request.state.llm_usage = []
        match = _ORG_PATH.search(request.url.path)
        request.state.org_id = UUID(match.group(1)) if match else None
        request.state.api_endpoint = request.url.path

        response = await call_next(request)

        org_id = getattr(request.state, "org_id", None)
        endpoint = getattr(request.state, "api_endpoint", request.url.path)
        for entry in getattr(request.state, "llm_usage", []):
            monitoring_service.record_llm_usage(
                endpoint=entry.get("endpoint", endpoint),
                org_id=entry.get("org_id", org_id),
                model=entry["model"],
                tokens_in=int(entry.get("tokens_in", 0)),
                tokens_out=int(entry.get("tokens_out", 0)),
            )

        return response


def record_request_llm_usage(
    request: Request,
    *,
    model: str,
    tokens_in: int,
    tokens_out: int,
    endpoint: str | None = None,
) -> None:
    """Append LLM usage to the current request for middleware flush."""
    if not hasattr(request.state, "llm_usage"):
        request.state.llm_usage = []
    request.state.llm_usage.append(
        {
            "endpoint": endpoint or getattr(request.state, "api_endpoint", "unknown"),
            "org_id": getattr(request.state, "org_id", None),
            "model": model,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
        }
    )
