"""Health check endpoints."""

import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as redis
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse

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
        await client.close()
        latency = int((time.time() - start) * 1000)
        return ServiceHealth(status="healthy", latency_ms=latency)
    except Exception:
        return ServiceHealth(status="unhealthy", latency_ms=0)


async def check_qdrant() -> ServiceHealth:
    """Check Qdrant health."""
    start = time.time()
    try:
        client = QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
            timeout=5,
        )
        client.get_collections()
        latency = int((time.time() - start) * 1000)
        return ServiceHealth(status="healthy", latency_ms=latency)
    except (UnexpectedResponse, Exception):
        return ServiceHealth(status="unhealthy", latency_ms=0)


async def check_s3() -> ServiceHealth:
    """Check S3/MinIO health."""
    start = time.time()
    try:
        from app.services.storage import storage_service
        # Try to list buckets or check connection
        if hasattr(storage_service, 'client'):
            # For S3-compatible storage
            storage_service.client.list_buckets()
        latency = int((time.time() - start) * 1000)
        return ServiceHealth(status="healthy", latency_ms=latency)
    except Exception:
        return ServiceHealth(status="unhealthy", latency_ms=0)


async def check_openai() -> ServiceHealth:
    """Check OpenAI API health."""
    start = time.time()
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            timeout=5.0,
        )
        # Simple check - try to get models list (lightweight)
        await client.models.list()
        latency = int((time.time() - start) * 1000)
        return ServiceHealth(status="healthy", latency_ms=latency)
    except Exception:
        return ServiceHealth(status="unhealthy", latency_ms=0)


@router.get("/health", response_model=HealthResponse)
async def health_check(
    db: AsyncSession = Depends(get_db),
) -> HealthResponse:
    """Check health of all services.
    
    Returns:
        Health status of all dependent services.
    """
    # Check all services in parallel
    import asyncio
    postgres_health, redis_health, qdrant_health, s3_health, openai_health = await asyncio.gather(
        check_postgres(db),
        check_redis(),
        check_qdrant(),
        check_s3(),
        check_openai(),
        return_exceptions=True,
    )
    
    # Handle exceptions
    if isinstance(postgres_health, Exception):
        postgres_health = ServiceHealth(status="unhealthy", latency_ms=0)
    if isinstance(redis_health, Exception):
        redis_health = ServiceHealth(status="unhealthy", latency_ms=0)
    if isinstance(qdrant_health, Exception):
        qdrant_health = ServiceHealth(status="unhealthy", latency_ms=0)
    if isinstance(s3_health, Exception):
        s3_health = ServiceHealth(status="unhealthy", latency_ms=0)
    if isinstance(openai_health, Exception):
        openai_health = ServiceHealth(status="unhealthy", latency_ms=0)
    
    services = {
        "database": postgres_health,
        "redis": redis_health,
        "qdrant": qdrant_health,
        "storage": s3_health,
        "openai": openai_health,
    }
    
    # Overall status is healthy only if all services are healthy
    all_healthy = all(s.status == "healthy" for s in services.values())
    overall_status = "healthy" if all_healthy else "degraded"
    
    return HealthResponse(
        status=overall_status,
        timestamp=datetime.now(timezone.utc),
        version="0.1.0",
        services=services,
    )
