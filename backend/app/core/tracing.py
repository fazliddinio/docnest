"""OpenTelemetry tracing for RAG pipeline stages."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.trace import Span, Status, StatusCode

from app.core.config import settings

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

_trace_id: ContextVar[str | None] = ContextVar("trace_id", default=None)
_tracer: trace.Tracer | None = None


def init_tracing() -> None:
    """Initialize the global tracer provider (idempotent)."""
    global _tracer
    if _tracer is not None:
        return

    resource = Resource.create({"service.name": settings.app_name})
    provider = TracerProvider(resource=resource)
    if settings.otel_console_export:
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
    _tracer = trace.get_tracer("docnest")


def get_tracer() -> trace.Tracer:
    if _tracer is None:
        init_tracing()
    return trace.get_tracer("docnest")


def parse_trace_id(value: str | None) -> str | None:
    """Normalise a client-supplied trace ID to 32 hex digits; None if it is not one.

    Browsers send a UUID with dashes (36 characters), which does not fit `rag_logs.trace_id`.
    """
    try:
        return uuid.UUID(value).hex if value else None
    except ValueError:
        return None


def new_trace_id() -> str:
    """Generate a 32-char hex trace id compatible with W3C trace context."""
    return uuid.uuid4().hex


def set_trace_id(trace_id: str) -> None:
    _trace_id.set(trace_id)


def get_trace_id() -> str | None:
    return _trace_id.get()


def current_trace_id() -> str:
    """Return active trace id or derive from OTEL span context."""
    tid = get_trace_id()
    if tid:
        return tid
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if ctx.is_valid:
        return format(ctx.trace_id, "032x")
    return new_trace_id()


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[Span]:
    """Sync span context manager for Celery / blocking stages."""
    tracer = get_tracer()
    with tracer.start_as_current_span(name) as sp:
        for key, value in attributes.items():
            if value is not None:
                sp.set_attribute(key, str(value))
        try:
            yield sp
        except Exception as exc:
            sp.set_status(Status(StatusCode.ERROR, str(exc)))
            sp.record_exception(exc)
            raise


@asynccontextmanager
async def async_span(name: str, **attributes: Any) -> AsyncIterator[Span]:
    """Async span wrapper (OTEL sync API is safe in async code)."""
    with span(name, **attributes) as sp:
        yield sp


def record_stage(
    stage: str,
    *,
    org_id: str | None = None,
    duration_ms: float | None = None,
    **extra: Any,
) -> None:
    """Add a lightweight event on the current span."""
    sp = trace.get_current_span()
    attrs = {"stage": stage, **extra}
    if org_id:
        attrs["org_id"] = org_id
    if duration_ms is not None:
        attrs["duration_ms"] = duration_ms
    sp.add_event(f"rag.{stage}", attributes={k: str(v) for k, v in attrs.items()})
