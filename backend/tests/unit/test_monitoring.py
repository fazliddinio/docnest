"""Unit tests for monitoring service."""

import pytest
from unittest.mock import patch, MagicMock
from uuid import uuid4

from app.services.monitoring import MonitoringService, get_metrics


def test_record_http_request():
    """Test HTTP request recording."""
    MonitoringService.record_http_request(
        method="GET",
        endpoint="/api/v1/documents",
        status_code=200,
        duration=0.1,
    )
    # Metrics should be recorded (no exception means success)


def test_record_document_upload():
    """Test document upload recording."""
    org_id = uuid4()
    MonitoringService.record_document_upload(org_id, "success")
    # Metrics should be recorded


def test_record_document_processing():
    """Test document processing recording."""
    MonitoringService.record_document_processing("success", 5.0)
    # Metrics should be recorded


def test_record_search():
    """Test search query recording."""
    org_id = uuid4()
    MonitoringService.record_search("hybrid", org_id, 0.5)
    # Metrics should be recorded


def test_record_rag():
    """Test RAG query recording."""
    org_id = uuid4()
    MonitoringService.record_rag(org_id, 2.0)
    # Metrics should be recorded


def test_record_embedding_generation():
    """Test embedding generation recording."""
    MonitoringService.record_embedding_generation(0.5, cached=False)
    MonitoringService.record_embedding_generation(0.1, cached=True)
    # Metrics should be recorded


@pytest.mark.asyncio
async def test_track_operation():
    """Test operation tracking context manager."""
    async with MonitoringService.track_operation("test_operation"):
        pass
    # Should complete without error


def test_get_metrics():
    """Test metrics endpoint."""
    metrics = get_metrics()
    assert isinstance(metrics, bytes)
    assert len(metrics) > 0

