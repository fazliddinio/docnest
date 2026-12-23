"""FastAPI main application module."""

from __future__ import annotations

import time
import uuid
from collections.abc import Mapping
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app import __version__
from app.api.health_probes import router as health_probes_router
from app.api.v1.router import router as api_v1_router
from app.core.config import settings
from app.core.exceptions import DocNestError
from app.core.logging import bind_request_context, configure_logging, get_logger
from app.core.problem import problem_response
from app.core.redis import close_redis_pool
from app.core.tracing import (
    current_trace_id,
    init_tracing,
    new_trace_id,
    parse_trace_id,
    set_trace_id,
)
from app.middleware.cost_tracking import CostTrackingMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.services.monitoring import get_metrics

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

configure_logging()
logger = get_logger("api")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    if settings.otel_enabled:
        init_tracing()
    logger.info("startup", environment=settings.environment)
    yield
    await close_redis_pool()
    logger.info("shutdown")


app = FastAPI(
    title=settings.app_name,
    description="Multi-tenant document search and question answering with cited sources",
    version=__version__,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    openapi_url="/openapi.json" if not settings.is_production else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(CostTrackingMiddleware)
app.add_middleware(RateLimitMiddleware)


class TracingMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        from app.services.monitoring import monitoring_service

        trace_id = parse_trace_id(request.headers.get("X-Trace-ID")) or new_trace_id()
        request_id = request.headers.get("X-Request-ID", "")[:64] or str(uuid.uuid4())[:8]
        set_trace_id(trace_id)
        request.state.trace_id = trace_id
        request.state.request_id = request_id

        org_id: str | None = None
        parts = request.url.path.split("/")
        if "organizations" in parts:
            idx = parts.index("organizations")
            if idx + 1 < len(parts):
                org_id = parts[idx + 1]

        bind_request_context(
            trace_id=trace_id,
            org_id=org_id,
            route=request.url.path,
            request_id=request_id,
        )

        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start

        response.headers["X-Trace-ID"] = current_trace_id()
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time"] = str(duration)

        monitoring_service.record_http_request(
            method=request.method,
            # The route template, not the raw path: IDs would create a new time series each
            endpoint=getattr(request.scope.get("route"), "path", "unmatched"),
            status_code=response.status_code,
            duration=duration,
        )
        logger.info(
            "request_completed",
            method=request.method,
            status_code=response.status_code,
            duration_ms=round(duration * 1000, 2),
        )
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(TracingMiddleware)


@app.exception_handler(DocNestError)
async def docnest_error_handler(request: Request, exc: DocNestError) -> JSONResponse:
    logger.warning(
        "domain_error",
        code=exc.code,
        error=exc.message,
    )
    return problem_response(
        request,
        status=exc.status_code,
        title=exc.code.replace("_", " ").title(),
        detail=exc.message,
        code=exc.code,
        errors=exc.details if exc.details else None,
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "unhandled_exception",
        error_type=type(exc).__name__,
        error=str(exc),
    )
    detail = str(exc) if settings.debug else "An unexpected error occurred"
    return problem_response(
        request,
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        title="Internal Server Error",
        detail=detail,
        code="INTERNAL_ERROR",
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail
    error_code = "HTTP_ERROR"
    errors: dict[str, str] | None = None
    if isinstance(detail, Mapping):
        message = str(detail.get("message", detail))
        error_code = str(detail.get("code", error_code))
        errors = {k: str(v) for k, v in detail.items() if k not in {"code", "message"}}
    else:
        message = str(detail)
    status_code_map = {
        400: "VALIDATION_ERROR",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        429: "RATE_LIMITED",
        500: "INTERNAL_ERROR",
        503: "SERVICE_UNAVAILABLE",
    }
    if error_code == "HTTP_ERROR":
        error_code = status_code_map.get(exc.status_code, "HTTP_ERROR")
    return problem_response(
        request,
        status=exc.status_code,
        title=error_code.replace("_", " ").title(),
        detail=str(message),
        code=error_code,
        errors=errors,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    field_errors: dict[str, str] = {}
    for error in exc.errors():
        field = ".".join(str(x) for x in error["loc"])
        field_errors[field] = error["msg"]
    return problem_response(
        request,
        status=status.HTTP_422_UNPROCESSABLE_CONTENT,
        title="Validation Error",
        detail="Request validation failed",
        code="VALIDATION_ERROR",
        errors=field_errors,
    )


app.include_router(health_probes_router)
app.include_router(api_v1_router, prefix=settings.api_v1_prefix)


@app.get("/metrics")
async def metrics() -> Response:
    return Response(content=get_metrics(), media_type="text/plain")


@app.get("/")
async def root() -> dict[str, str | None]:
    return {
        "name": settings.app_name,
        "version": __version__,
        "docs": "/docs" if not settings.is_production else None,
    }
