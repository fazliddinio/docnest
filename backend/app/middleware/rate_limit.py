"""Rate limiting middleware."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.deps import get_client_ip
from app.core.problem import problem_response
from app.core.security import decode_token
from app.services.rate_limit import check_rate_limit

if TYPE_CHECKING:
    from starlette.middleware.base import RequestResponseEndpoint
    from starlette.responses import Response

EXEMPT_PATHS = frozenset(
    {
        "/",
        "/docs",
        "/health",
        "/health/live",
        "/health/ready",
        "/api/v1/health",
        "/metrics",
        "/openapi.json",
        "/redoc",
    }
)


def _client_key(request: Request) -> str:
    """Signed-in user if the token is valid, otherwise the client address.

    The web app calls the API through its own server, so all its users share one address
    and would share one bucket if the limit went by address alone.
    """
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token:
        payload = decode_token(token)
        if payload and payload.get("sub"):
            return f"user:{payload['sub']}"
    return f"ip:{get_client_ip(request) or 'unknown'}"


def _endpoint_type(request: Request) -> str:
    path = request.url.path
    if "/search" in path:
        return "search"
    if "/rag" in path:
        return "rag"
    if path.endswith("/documents") and request.method == "POST":
        return "upload"
    return "api_global"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Apply per-user (or per-address) limits to every non-exempt request."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in EXEMPT_PATHS:
            return await call_next(request)

        # Only the check is guarded. An error raised by the endpoint must propagate:
        # catching it here would run the request a second time.
        try:
            result = await check_rate_limit(
                key=_client_key(request),
                endpoint_type=_endpoint_type(request),
            )
        except HTTPException as exc:
            detail: Any = exc.detail
            limited = problem_response(
                request,
                status=status.HTTP_429_TOO_MANY_REQUESTS,
                title="Rate Limited",
                detail=detail["message"],
                code="RATE_LIMITED",
            )
            limited.headers["Retry-After"] = str(detail["retry_after"])
            return limited

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(result.limit)
        response.headers["X-RateLimit-Remaining"] = str(result.remaining)
        response.headers["X-RateLimit-Reset"] = str(int(result.reset_at))
        return response
