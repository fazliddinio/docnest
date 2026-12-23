"""Health check endpoints."""

import asyncio
import time
from datetime import UTC, datetime

import redis.asyncio as redis
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.core.config import settings
from app.core.database import get_db
from app.schemas.common import BaseSchema

router = APIRouter()


class ServiceHealth(BaseSchema):
    """Individual service health status."""

    status: str
    latency_ms: int


class HealthResponse(BaseSchema):
    """Health check response."""

    status: str
    timestamp: datetime
    version: str
    services: dict[str, ServiceHealth]


async def check_postgres(db: AsyncSession) -> ServiceHealth:
    """Check PostgreSQL health."""
    start = time.time()
    try:
        await db.execute(text("SELECT 1"))
        latency = int((time.time() - start) * 1000)
        return ServiceHealth(status="healthy", latency_ms=latency)
    except Exception:
        return ServiceHealth(status="unhealthy", latency_ms=0)


async def check_redis() -> ServiceHealth:
    """Check Redis health."""
    start = time.time()
    try:
        client = redis.from_url(settings.redis_url)
        await client.ping()
        await client.aclose()
        latency = int((time.time() - start) * 1000)
        return ServiceHealth(status="healthy", latency_ms=latency)
    except Exception:
        return ServiceHealth(status="unhealthy", latency_ms=0)


async def check_qdrant() -> ServiceHealth:
    """Check Qdrant health."""
    from app.services.async_io import run_blocking

    start = time.time()
    try:
        from qdrant_client import QdrantClient

        def _ping() -> None:
            client = QdrantClient(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key,
                timeout=5,
                check_compatibility=False,
            )
            client.get_collections()

        await run_blocking(_ping)
        latency = int((time.time() - start) * 1000)
        return ServiceHealth(status="healthy", latency_ms=latency)
    except Exception:
        return ServiceHealth(status="unhealthy", latency_ms=0)


async def check_s3() -> ServiceHealth:
    """Check S3/MinIO health."""
    from app.services.async_io import run_blocking

    start = time.time()
    try:
        from app.services.storage import storage_service

        if hasattr(storage_service, "client"):

            def _ping() -> None:
                storage_service.client.list_buckets()

            await run_blocking(_ping)
        latency = int((time.time() - start) * 1000)
        return ServiceHealth(status="healthy", latency_ms=latency)
    except Exception:
        return ServiceHealth(status="unhealthy", latency_ms=0)


def check_openai() -> ServiceHealth:
    """Report whether an LLM key is configured, without calling the provider.

    This endpoint is public, so it must not trigger outbound (billable) requests.
    """
    return ServiceHealth(
        status="healthy" if settings.openai_api_key else "not_configured", latency_ms=0
    )


@router.get("/health", response_model=HealthResponse)
async def health_check(
    db: AsyncSession = Depends(get_db),
) -> HealthResponse:
    """Check health of all services."""
    database, redis_health, qdrant, storage = await asyncio.gather(
        check_postgres(db), check_redis(), check_qdrant(), check_s3()
    )
    services = {
        "database": database,
        "redis": redis_health,
        "qdrant": qdrant,
        "storage": storage,
        "openai": check_openai(),
    }
    degraded = any(s.status == "unhealthy" for s in services.values())

    return HealthResponse(
        status="degraded" if degraded else "healthy",
        timestamp=datetime.now(UTC),
        version=__version__,
        services=services,
    )
