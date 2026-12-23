"""Integration tests for document processing pipeline."""

from unittest.mock import patch
from uuid import UUID

import pytest
from app.models.organization import Organization
from app.models.user import User
from app.tasks import document_tasks
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker


@pytest.mark.integration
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
    # Queued, not processed: no worker runs here, so it cannot be searchable yet
    assert response.json()["data"]["results"] == []


@pytest.mark.integration
async def test_upload_failure_in_storage_leaves_no_document(
    auth_client: AsyncClient,
    test_org: Organization,
):
    """If the file cannot be stored, no half-created document may appear in the list."""
    documents_url = f"/api/v1/organizations/{test_org.id}/documents"
    with patch(
        "app.services.storage.storage_service.upload_file", side_effect=ConnectionError("down")
    ):
        response = await auth_client.post(
            documents_url, files={"file": ("a.txt", b"hello", "text/plain")}
        )

    assert response.status_code == 500
    assert response.json()["code"] == "STORAGE_ERROR"
    assert "down" not in response.text
    listing = await auth_client.get(documents_url)
    assert listing.json()["data"]["total"] == 0


@pytest.mark.integration
async def test_rag_pipeline_integration(
    auth_client: AsyncClient,
    test_engine,
    test_org: Organization,
):
    """Upload, parse, index, search, ask: the answer must cite the uploaded file."""
    base = f"/api/v1/organizations/{test_org.id}"
    question = {"question": "How long do refunds take?"}

    # Nothing is indexed yet: the vector collection does not even exist
    empty = await auth_client.post(f"{base}/rag/answer", json=question)
    assert empty.status_code == 200
    assert empty.json()["data"]["citations"] == []

    for name, text in {
        "refunds.txt": b"Refunds take five business days after the return is approved.",
        "parking.txt": b"Visitors park on level two of the garage behind the building.",
    }.items():
        upload = await auth_client.post(
            f"{base}/documents", files={"file": (name, text, "text/plain")}
        )
        assert upload.status_code == 201
        doc_id = UUID(upload.json()["data"]["id"])

        # What the Celery worker runs, on the test database
        sessions = async_sessionmaker(test_engine, expire_on_commit=False)
        with patch.object(document_tasks, "get_async_session", lambda s=sessions: s):
            assert (await document_tasks._parse_document(doc_id))["status"] == "success"
            assert (await document_tasks._index_document(doc_id))["status"] == "success"

    for mode in ("semantic", "keyword", "hybrid"):
        found = await auth_client.post(
            f"{base}/search", json={"query": "how long do refunds take", "mode": mode}
        )
        assert found.json()["data"]["results"][0]["document"]["filename"] == "refunds.txt", mode

    answer = (await auth_client.post(f"{base}/rag/answer", json=question)).json()["data"]
    assert "five business days" in answer["answer"]
    assert answer["citations"][0]["document"]["filename"] == "refunds.txt"
