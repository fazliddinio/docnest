"""Structured logging with request context and secret redaction."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any

import structlog

from app.core.config import settings
from app.core.tracing import get_trace_id

if TYPE_CHECKING:
    from structlog.typing import EventDict

_REDACT_PATTERNS = (
    (
        re.compile(r"(?i)(api[_-]?key|secret|password|authorization|bearer)\s*[:=]\s*\S+"),
        r"\1=[REDACTED]",
    ),
    (re.compile(r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"), "[REDACTED_JWT]"),
    (re.compile(r"sk-[A-Za-z0-9]{20,}"), "[REDACTED_KEY]"),
)


def _redact_event(_: Any, __: str, event_dict: EventDict) -> EventDict:
    """Strip secrets and truncate sensitive large fields."""
    for key in list(event_dict.keys()):
        value = event_dict[key]
        if key in {
            "question",
            "answer",
            "prompt",
            "content",
            "text",
            "answer_text",
            "question_text",
        }:
            if isinstance(value, str):
                event_dict[f"{key}_len"] = len(value)
                event_dict[f"{key}_hash"] = str(hash(value))[:12]
                event_dict.pop(key, None)
            continue
        if isinstance(value, str):
            redacted = value
            for pattern, repl in _REDACT_PATTERNS:
                redacted = pattern.sub(repl, redacted)
            event_dict[key] = redacted
    return event_dict


def _add_context(_: Any, __: str, event_dict: EventDict) -> EventDict:
    from structlog.contextvars import get_contextvars

    ctx = get_contextvars()
    for field in ("trace_id", "org_id", "user_id", "route", "request_id"):
        if field in ctx and field not in event_dict:
            event_dict[field] = ctx[field]
    tid = get_trace_id()
    if tid and "trace_id" not in event_dict:
        event_dict["trace_id"] = tid
    return event_dict


def configure_logging() -> None:
    """Configure structlog + stdlib JSON logging once at startup."""
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(format="%(message)s", level=log_level)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            _add_context,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            _redact_event,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def bind_request_context(
    *,
    trace_id: str | None = None,
    org_id: str | None = None,
    user_id: str | None = None,
    route: str | None = None,
    request_id: str | None = None,
) -> None:
    """Bind per-request fields for all subsequent log lines."""
    fields = {
        "trace_id": trace_id,
        "org_id": org_id,
        "user_id": user_id,
        "route": route,
        "request_id": request_id,
    }
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(**{k: v for k, v in fields.items() if v is not None})


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name or "docnest")
