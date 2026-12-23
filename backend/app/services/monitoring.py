"""Monitoring and observability service."""

import time
from contextlib import asynccontextmanager
from uuid import UUID

import structlog
from prometheus_client import Counter, Gauge, Histogram, generate_latest

logger = structlog.get_logger()

# Prometheus metrics
http_requests_total = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)

http_request_duration = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration",
    ["method", "endpoint"],
)

document_uploads_total = Counter(
    "document_uploads_total",
    "Total document uploads",
    ["org_id", "status"],
)

document_processing_duration = Histogram(
    "document_processing_duration_seconds",
    "Document processing duration",
    ["status"],
)

search_queries_total = Counter(
    "search_queries_total",
    "Total search queries",
    ["mode", "org_id"],
)

search_duration = Histogram(
    "search_duration_seconds",
    "Search query duration",
)

rag_queries_total = Counter(
    "rag_queries_total",
    "Total RAG queries",
    ["org_id"],
)

rag_duration = Histogram(
    "rag_duration_seconds",
    "RAG query duration",
)

active_connections = Gauge(
    "active_connections",
    "Number of active connections",
)

embedding_generation_duration = Histogram(
    "embedding_generation_duration_seconds",
    "Embedding generation duration",
)

embedding_cache_hits = Counter(
    "embedding_cache_hits_total",
    "Total embedding cache hits",
)

embedding_cache_misses = Counter(
    "embedding_cache_misses_total",
    "Total embedding cache misses",
)

llm_tokens_in_total = Counter(
    "llm_tokens_in_total",
    "LLM prompt tokens consumed",
    ["endpoint", "org_id", "model"],
)

llm_tokens_out_total = Counter(
    "llm_tokens_out_total",
    "LLM completion tokens consumed",
    ["endpoint", "org_id", "model"],
)

llm_cost_usd_total = Counter(
    "llm_cost_usd_total",
    "Estimated LLM cost in USD",
    ["endpoint", "org_id", "model"],
)

rag_response_cache_hits = Counter(
    "rag_response_cache_hits_total",
    "RAG response cache hits",
)

semantic_search_cache_hits = Counter(
    "semantic_search_cache_hits_total",
    "Semantic search cache hits",
)


class MonitoringService:
    """Service for monitoring and metrics collection."""

    @staticmethod
    def record_http_request(
        method: str,
        endpoint: str,
        status_code: int,
        duration: float,
    ):
        """Record HTTP request metrics.

        Args:
            method: HTTP method.
            endpoint: Endpoint path.
            status_code: Response status code.
            duration: Request duration in seconds.
        """
        http_requests_total.labels(
            method=method,
            endpoint=endpoint,
            status=status_code,
        ).inc()

        http_request_duration.labels(
            method=method,
            endpoint=endpoint,
        ).observe(duration)

    @staticmethod
    def record_document_upload(org_id: UUID, status: str):
        """Record document upload.

        Args:
            org_id: Organization ID.
            status: Upload status.
        """
        document_uploads_total.labels(
            org_id=str(org_id),
            status=status,
        ).inc()

    @staticmethod
    def record_document_processing(status: str, duration: float):
        """Record document processing.

        Args:
            status: Processing status.
            duration: Processing duration in seconds.
        """
        document_processing_duration.labels(status=status).observe(duration)

    @staticmethod
    def record_search(mode: str, org_id: UUID, duration: float):
        """Record search query.

        Args:
            mode: Search mode.
            org_id: Organization ID.
            duration: Search duration in seconds.
        """
        search_queries_total.labels(mode=mode, org_id=str(org_id)).inc()
        search_duration.observe(duration)

    @staticmethod
    def record_rag(org_id: UUID, duration: float):
        """Record RAG query.

        Args:
            org_id: Organization ID.
            duration: RAG duration in seconds.
        """
        rag_queries_total.labels(org_id=str(org_id)).inc()
        rag_duration.observe(duration)

    @staticmethod
    def record_embedding_generation(duration: float, cached: bool = False):
        """Record embedding generation."""
        embedding_generation_duration.observe(duration)
        if cached:
            embedding_cache_hits.inc()
        else:
            embedding_cache_misses.inc()

    @staticmethod
    def record_llm_usage(
        *,
        endpoint: str,
        org_id: UUID | None,
        model: str,
        tokens_in: int,
        tokens_out: int,
    ) -> float:
        """Record token usage and estimated cost; returns estimated USD."""
        from app.core.config import settings

        org_label = str(org_id) if org_id else "unknown"
        tokens_in = int(tokens_in or 0)
        tokens_out = int(tokens_out or 0)
        llm_tokens_in_total.labels(endpoint=endpoint, org_id=org_label, model=model).inc(tokens_in)
        llm_tokens_out_total.labels(endpoint=endpoint, org_id=org_label, model=model).inc(
            tokens_out
        )

        pricing = settings.llm_pricing_per_1k_tokens.get(model, {"input": 0.0, "output": 0.0})
        cost = (tokens_in * pricing.get("input", 0.0) / 1000) + (
            tokens_out * pricing.get("output", 0.0) / 1000
        )
        if cost > 0:
            llm_cost_usd_total.labels(endpoint=endpoint, org_id=org_label, model=model).inc(cost)
        return cost

    @staticmethod
    def record_rag_cache_hit() -> None:
        rag_response_cache_hits.inc()

    @staticmethod
    def record_semantic_cache_hit() -> None:
        semantic_search_cache_hits.inc()

    @staticmethod
    @asynccontextmanager
    async def track_operation(operation_name: str):
        """Context manager to track operation duration.

        Args:
            operation_name: Name of the operation.

        Yields:
            None
        """
        start_time = time.time()
        try:
            yield
        finally:
            duration = time.time() - start_time
            logger.info(
                "Operation completed",
                operation=operation_name,
                duration_seconds=duration,
            )


# Singleton instance
monitoring_service = MonitoringService()


def get_metrics() -> bytes:
    """Get Prometheus metrics in text format."""
    return generate_latest()
