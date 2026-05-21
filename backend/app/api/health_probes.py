"""Kubernetes liveness/readiness probe endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.health import check_postgres, check_qdrant, check_redis
from app.core.database import get_db
from app.schemas.common import BaseSchema

router = APIRouter(tags=["Health"])


class LiveResponse(BaseSchema):
    status: str
    timestamp: datetime


class ReadyResponse(BaseSchema):
    status: str
    timestamp: datetime
    checks: dict[str, str]


@router.get("/health/live", response_model=LiveResponse)
async def liveness() -> LiveResponse:
    """Process is alive (k8s livenessProbe)."""
    return LiveResponse(status="alive", timestamp=datetime.now(timezone.utc))


@router.get("/health/ready", response_model=ReadyResponse)
async def readiness(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> ReadyResponse:
    """Critical dependencies reachable (k8s readinessProbe)."""
    import asyncio

    postgres, redis_h, qdrant_h = await asyncio.gather(
        check_postgres(db),
        check_redis(),
        check_qdrant(),
        return_exceptions=True,
    )

    checks: dict[str, str] = {}
    for name, result in (
        ("database", postgres),
        ("redis", redis_h),
        ("qdrant", qdrant_h),
    ):
        if isinstance(result, Exception):
            checks[name] = "unhealthy"
        else:
            checks[name] = result.status

    ready = all(v == "healthy" for v in checks.values())
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadyResponse(
        status="ready" if ready else "not_ready",
        timestamp=datetime.now(timezone.utc),
        checks=checks,
    )
