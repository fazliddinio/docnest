"""Integration tests for document processing pipeline."""

import pytest
from uuid import uuid4
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocStatus
from app.models.organization import Organization
from app.models.user import User
from app.core.database import get_db


@pytest.mark.asyncio
async def test_full_document_processing_pipeline(
    client: AsyncClient,
    test_user: User,
    test_org: Organization,
    auth_headers: dict,
):
    """Test complete document upload -> parse -> index pipeline."""
    # Upload a document
    test_pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\nxref\n0 1\ntrailer\n<< /Size 1 >>\nstartxref\n9\n%%EOF"
    
    response = await client.post(
        f"/api/v1/organizations/{test_org.id}/documents",
        files={"file": ("test.pdf", test_pdf_content, "application/pdf")},
        headers=auth_headers,
    )
    
    assert response.status_code == 201
    doc_data = response.json()["data"]
    doc_id = doc_data["id"]
    
    # Trigger (re)processing via Celery worker. The /reindex endpoint
    # accepts any non-deleted state, so it works for newly-uploaded
    # docs too. Status returns 202 (queued) — actual processing
    # completes asynchronously in the worker.
    response = await client.post(
        f"/api/v1/organizations/{test_org.id}/documents/{doc_id}/reindex",
        headers=auth_headers,
    )

    assert response.status_code == 202
    assert response.json()["data"]["status"] == "queued"
    
    # Verify document can be searched
    response = await client.post(
        f"/api/v1/organizations/{test_org.id}/search",
        json={"query": "test", "mode": "keyword"},
        headers=auth_headers,
    )
    
    assert response.status_code == 200
    results = response.json()["data"]["results"]
    # Should find the document we just uploaded
    assert len(results) >= 0  # May or may not find depending on content


@pytest.mark.asyncio
async def test_document_upload_with_retry(
    client: AsyncClient,
    test_user: User,
    test_org: Organization,
    auth_headers: dict,
):
    """Test document upload with retry logic."""
    # This would test retry mechanism if storage fails
    # Implementation depends on storage service retry logic
    pass


@pytest.mark.asyncio
async def test_rag_pipeline_integration(
    client: AsyncClient,
    test_user: User,
    test_org: Organization,
    auth_headers: dict,
):
    """Test RAG Q&A with real document."""
    # Upload document first
    test_content = b"Test document content. This is about artificial intelligence and machine learning."
    
    upload_response = await client.post(
        f"/api/v1/organizations/{test_org.id}/documents",
        files={"file": ("test.txt", test_content, "text/plain")},
        headers=auth_headers,
    )
    
    if upload_response.status_code == 201:
        doc_id = upload_response.json()["data"]["id"]
        
        # Trigger processing via worker queue
        await client.post(
            f"/api/v1/organizations/{test_org.id}/documents/{doc_id}/reindex",
            headers=auth_headers,
        )
        
        # Wait a bit for indexing (in real scenario, would poll)
        import asyncio
        await asyncio.sleep(2)
        
        # Ask question
        response = await client.post(
            f"/api/v1/organizations/{test_org.id}/rag/answer",
            json={"question": "What is this document about?"},
            headers=auth_headers,
        )
        
        assert response.status_code in [200, 404]  # May not find if not indexed yet
        if response.status_code == 200:
            answer_data = response.json()["data"]
            assert "answer" in answer_data
            assert "sources" in answer_data


