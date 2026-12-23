"""End-to-end tests simulating real user journeys."""

from uuid import uuid4

import pytest
from httpx import AsyncClient


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_new_user_onboarding_journey(client: AsyncClient):
    """E2E test: New user signs up, creates org, uploads document, searches."""
    # Step 1: Register
    email = f"e2e-{uuid4().hex[:8]}@test.com"
    password = "SecurePass123!@#"

    register_response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "name": "E2E Test User",
            "password": password,
            "organization_name": "E2E Test Org",
        },
    )
    assert register_response.status_code == 201

    # Step 2: Login
    login_response = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_response.status_code == 200
    token = login_response.json()["data"]["tokens"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Step 3: Get user info
    me_response = await client.get("/api/v1/auth/me", headers=headers)
    assert me_response.status_code == 200
    user_data = me_response.json()["data"]["user"]
    assert user_data["email"] == email

    # Step 4: List organizations (should have one from registration)
    orgs_response = await client.get("/api/v1/organizations", headers=headers)
    assert orgs_response.status_code == 200
    orgs = orgs_response.json()["data"]["items"]
    assert len(orgs) >= 1
    org_id = orgs[0]["id"]

    # Step 5: Upload a document
    test_content = b"Test document content for E2E testing. This contains some keywords."
    upload_response = await client.post(
        f"/api/v1/organizations/{org_id}/documents",
        files={"file": ("e2e-test.txt", test_content, "text/plain")},
        headers=headers,
    )
    assert upload_response.status_code == 201
    doc_data = upload_response.json()["data"]
    doc_id = doc_data["id"]

    # Step 6: Check document status
    doc_response = await client.get(
        f"/api/v1/organizations/{org_id}/documents/{doc_id}",
        headers=headers,
    )
    assert doc_response.status_code == 200

    # Step 7: List documents
    docs_response = await client.get(
        f"/api/v1/organizations/{org_id}/documents",
        headers=headers,
    )
    assert docs_response.status_code == 200
    docs = docs_response.json()["data"]["items"]
    assert len(docs) >= 1


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_search_and_rag_journey(
    auth_client: AsyncClient,
    test_org,
    test_document,
):
    """E2E test: User searches documents and uses RAG."""
    org_id = test_org.id

    # Step 1: Perform search
    search_response = await auth_client.post(
        f"/api/v1/organizations/{org_id}/search",
        json={
            "query": "test",
            "mode": "keyword",
            "limit": 10,
        },
    )
    assert search_response.status_code == 200
    search_data = search_response.json()["data"]
    assert "results" in search_data

    # Step 2: Try RAG (may not work if document not indexed, but should not error)
    rag_response = await auth_client.post(
        f"/api/v1/organizations/{org_id}/rag/answer",
        json={"question": "What is this document about?"},
    )
    # Should return 200 or 404 (if no indexed content)
    assert rag_response.status_code in [200, 404]


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_error_handling_journey(client: AsyncClient):
    """E2E test: Verify error handling across the application."""
    # Test 1: Invalid login
    login_response = await client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@test.com", "password": "wrong"},
    )
    assert login_response.status_code == 401
    assert login_response.headers["content-type"] == "application/problem+json"
    assert login_response.json()["code"] == "UNAUTHORIZED"

    # Test 2: Access protected endpoint without auth
    protected_response = await client.get("/api/v1/auth/me")
    assert protected_response.status_code == 401

    # Test 3: Invalid document ID
    fake_org_id = uuid4()
    fake_doc_id = uuid4()
    doc_response = await client.get(
        f"/api/v1/organizations/{fake_org_id}/documents/{fake_doc_id}",
        headers={"Authorization": "Bearer invalid_token"},
    )
    assert doc_response.status_code in [401, 404]
