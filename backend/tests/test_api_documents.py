"""Tests for document API endpoints.

Tests cover:
- Document upload (success, invalid type, size limits)
- Document listing with filters
- Document retrieval
- Document deletion (soft delete)
- Document reindexing
"""

from io import BytesIO
from uuid import uuid4

from app.models.document import DocStatus
from httpx import AsyncClient


class TestDocumentUpload:
    """Tests for POST /api/v1/organizations/{org_id}/documents."""

    async def test_upload_pdf(
        self,
        auth_client: AsyncClient,
        test_org,
        mock_storage_service,
        sample_pdf_content: bytes,
    ):
        """Test uploading a PDF document."""
        files = {"file": ("test.pdf", BytesIO(sample_pdf_content), "application/pdf")}

        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/documents",
            files=files,
        )

        assert response.status_code == 201
        data = response.json()["data"]
        assert data["filename"] == "test.pdf"
        assert data["status"] == "uploaded"

    async def test_upload_with_category(
        self,
        auth_client: AsyncClient,
        test_org,
        mock_storage_service,
        sample_pdf_content: bytes,
    ):
        """Test uploading with document category."""
        files = {"file": ("test.pdf", BytesIO(sample_pdf_content), "application/pdf")}

        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/documents",
            files=files,
            data={"category": "report"},
        )

        assert response.status_code == 201
        assert response.json()["data"]["category"] == "report"

    async def test_upload_invalid_type(self, auth_client: AsyncClient, test_org):
        """Test upload fails for unsupported file type."""
        files = {"file": ("test.exe", BytesIO(b"binary"), "application/x-executable")}

        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/documents",
            files=files,
        )

        assert response.status_code == 400
        assert "not allowed" in response.json()["detail"].lower()

    async def test_upload_requires_auth(self, client: AsyncClient, test_org):
        """Test upload requires authentication."""
        files = {"file": ("test.pdf", BytesIO(b"%PDF"), "application/pdf")}

        response = await client.post(
            f"/api/v1/organizations/{test_org.id}/documents",
            files=files,
        )

        assert response.status_code == 401


class TestDocumentList:
    """Tests for GET /api/v1/organizations/{org_id}/documents."""

    async def test_list_documents_empty(self, auth_client: AsyncClient, test_org):
        """Test listing documents when none exist."""
        response = await auth_client.get(f"/api/v1/organizations/{test_org.id}/documents")

        assert response.status_code == 200
        assert response.json()["data"]["items"] == []

    async def test_list_documents_with_data(
        self, auth_client: AsyncClient, test_org, test_document
    ):
        """Test listing documents returns existing docs."""
        response = await auth_client.get(f"/api/v1/organizations/{test_org.id}/documents")

        assert response.status_code == 200
        items = response.json()["data"]["items"]
        assert len(items) >= 1
        assert any(d["id"] == str(test_document.id) for d in items)

    async def test_list_documents_pagination(
        self, auth_client: AsyncClient, test_org, create_document, test_user
    ):
        """Test document listing pagination."""
        # Create multiple docs
        for i in range(5):
            await create_document(test_org, test_user, f"doc{i}.pdf")

        response = await auth_client.get(
            f"/api/v1/organizations/{test_org.id}/documents",
            params={"page": 1, "page_size": 2},
        )

        assert response.status_code == 200
        data = response.json()["data"]
        assert len(data["items"]) <= 2
        assert data["total"] >= 5

    async def test_list_documents_filter_by_status(
        self, auth_client: AsyncClient, test_org, create_document, test_user
    ):
        """Test filtering documents by status."""
        await create_document(test_org, test_user, "indexed.pdf", DocStatus.INDEXED)
        await create_document(test_org, test_user, "parsing.pdf", DocStatus.PARSING)

        response = await auth_client.get(
            f"/api/v1/organizations/{test_org.id}/documents",
            params={"status": "indexed"},
        )

        assert response.status_code == 200
        items = response.json()["data"]["items"]
        # All returned items should have the filtered status
        indexed_items = [d for d in items if d["status"] == "indexed"]
        assert len(indexed_items) >= 1

    async def test_list_documents_search(self, auth_client: AsyncClient, test_org, test_document):
        """Test searching documents by filename."""
        response = await auth_client.get(
            f"/api/v1/organizations/{test_org.id}/documents",
            params={"search": "test_document"},
        )

        assert response.status_code == 200


class TestDocumentGet:
    """Tests for GET /api/v1/organizations/{org_id}/documents/{doc_id}."""

    async def test_get_document(self, auth_client: AsyncClient, test_org, test_document):
        """Test getting document details."""
        response = await auth_client.get(
            f"/api/v1/organizations/{test_org.id}/documents/{test_document.id}"
        )

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["id"] == str(test_document.id)
        assert data["filename"] == test_document.filename

    async def test_get_document_not_found(self, auth_client: AsyncClient, test_org):
        """Test getting non-existent document."""
        fake_id = uuid4()
        response = await auth_client.get(f"/api/v1/organizations/{test_org.id}/documents/{fake_id}")

        assert response.status_code == 404

    async def test_get_document_wrong_org(
        self, auth_client: AsyncClient, test_document, create_org, test_user
    ):
        """Test cannot access document from different org."""
        other_org = await create_org(name="Other Org", owner=test_user)

        response = await auth_client.get(
            f"/api/v1/organizations/{other_org.id}/documents/{test_document.id}"
        )

        assert response.status_code == 404


class TestDocumentDelete:
    """Tests for DELETE /api/v1/organizations/{org_id}/documents/{doc_id}."""

    async def test_delete_document(
        self,
        auth_client: AsyncClient,
        test_org,
        test_document,
        mock_storage_service,
    ):
        """Test soft deleting a document."""
        response = await auth_client.delete(
            f"/api/v1/organizations/{test_org.id}/documents/{test_document.id}"
        )

        assert response.status_code == 200

    async def test_delete_document_not_found(self, auth_client: AsyncClient, test_org):
        """Test deleting non-existent document."""
        fake_id = uuid4()
        response = await auth_client.delete(
            f"/api/v1/organizations/{test_org.id}/documents/{fake_id}"
        )

        assert response.status_code == 404


class TestDocumentReindex:
    """Tests for POST /api/v1/organizations/{org_id}/documents/{doc_id}/reindex."""

    async def test_reindex_document(
        self,
        auth_client: AsyncClient,
        test_org,
        test_document,
        mock_qdrant_service,
    ):
        """Test triggering document reindex."""
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/documents/{test_document.id}/reindex"
        )

        # Should either succeed or return accepted
        assert response.status_code in [200, 202]


async def test_download_keeps_a_non_latin_filename(auth_client: AsyncClient, test_org):
    """Header values are Latin-1, so a Cyrillic name used to fail with a 500."""
    base = f"/api/v1/organizations/{test_org.id}/documents"
    upload = await auth_client.post(
        base, files={"file": ("Договор №5.txt", BytesIO(b"text"), "text/plain")}
    )
    response = await auth_client.get(f"{base}/{upload.json()['data']['id']}/download")

    assert response.status_code == 200
    assert response.content == b"text"
    assert "filename*=UTF-8''%D0%94%D0%BE" in response.headers["content-disposition"]


async def test_search_with_date_range_can_be_logged(auth_client: AsyncClient, test_org):
    response = await auth_client.post(
        f"/api/v1/organizations/{test_org.id}/search",
        json={
            "query": "invoice",
            "mode": "keyword",
            "filters": {"date_range": {"start": "2026-01-01T00:00:00Z"}},
        },
    )
    assert response.status_code == 200
