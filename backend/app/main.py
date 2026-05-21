"""FastAPI main application module."""

import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.health_probes import router as health_probes_router
from app.api.v1.router import router as api_v1_router
from app.core.config import settings
from app.core.logging import bind_request_context, configure_logging, get_logger
from app.core.redis import close_redis_pool
from app.core.tracing import current_trace_id, init_tracing, new_trace_id, set_trace_id
from app.schemas.common import ErrorDetail, ErrorResponse, MetaSchema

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
    description="Enterprise Document Intelligence & RAG Platform",
    version="0.1.0",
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

from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.cost_tracking import CostTrackingMiddleware

app.add_middleware(CostTrackingMiddleware)
app.add_middleware(RateLimitMiddleware)


@app.middleware("http")
async def tracing_and_logging_middleware(request: Request, call_next):
    """Bind trace/request context, emit structured access logs."""
    from app.services.monitoring import monitoring_service

    trace_id = request.headers.get("X-Trace-ID") or new_trace_id()
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:8]
    set_trace_id(trace_id)
    request.state.trace_id = trace_id
    request.state.request_id = request_id

    org_id = None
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

    start = time.time()
    response = await call_next(request)
    duration = time.time() - start

    response.headers["X-Trace-ID"] = current_trace_id()
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time"] = str(duration)

    monitoring_service.record_http_request(
        method=request.method,
        endpoint=request.url.path,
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


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response


def _meta(request: Request) -> MetaSchema:
    return MetaSchema(
        request_id=getattr(request.state, "request_id", None),
        trace_id=getattr(request.state, "trace_id", None) or current_trace_id(),
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(
        "unhandled_exception",
        error_type=type(exc).__name__,
        error=str(exc),
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error=ErrorDetail(
                code="INTERNAL_ERROR",
                message="An unexpected error occurred",
                details={"error": str(exc)} if settings.debug else None,
            ),
            meta=_meta(request),
        ).model_dump(mode="json"),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    request_id = getattr(request.state, "request_id", str(uuid.uuid4())[:8])
    message = exc.detail
    error_code = "HTTP_ERROR"
    details = None
    if isinstance(exc.detail, dict):
        message = exc.detail.get("message", str(exc.detail))
        error_code = exc.detail.get("code", error_code)
        details = exc.detail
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
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error=ErrorDetail(
                code=error_code,
                message=str(message),
                details=details if isinstance(details, dict) else None,
            ),
            meta=_meta(request),
        ).model_dump(mode="json"),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    details = {}
    for error in exc.errors():
        field = ".".join(str(x) for x in error["loc"])
        details[field] = error["msg"]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=ErrorResponse(
            error=ErrorDetail(
                code="VALIDATION_ERROR",
                message="Validation error",
                details=details,
            ),
            meta=_meta(request),
        ).model_dump(mode="json"),
    )


app.include_router(health_probes_router)
app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

from app.services.monitoring import get_metrics


@app.get("/metrics")
async def metrics():
    from fastapi.responses import Response

    return Response(content=get_metrics(), media_type="text/plain")


@app.get("/")
async def root():
    return {
        "name": settings.app_name,
        "version": "0.1.0",
        "docs": "/docs" if not settings.is_production else None,
    }
