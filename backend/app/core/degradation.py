"""Graceful degradation helpers."""

from __future__ import annotations

from app.core.logging import get_logger

log = get_logger("degradation")


def warn_degraded(component: str, reason: str, **extra) -> None:
    log.warning("service_degraded", component=component, reason=reason, **extra)
