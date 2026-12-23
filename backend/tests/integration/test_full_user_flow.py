"""Integration tests for complete user flows."""

from uuid import uuid4

import pytest
from app.models.organization import Organization
from app.models.user import User
from httpx import AsyncClient


@pytest.mark.integration
@pytest.mark.asyncio
async def test_complete_user_registration_and_login_flow(
    client: AsyncClient,
    user_data: dict,
):
    """Test complete flow: register -> login -> access protected endpoint."""
    # Register
    register_response = await client.post(
        "/api/v1/auth/register",
        json=user_data,
    )
    assert register_response.status_code == 201

    # Login
    login_response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": user_data["email"],
            "password": user_data["password"],
        },
    )
    assert login_response.status_code == 200
    token_data = login_response.json()["data"]["tokens"]
    assert "access_token" in token_data

    # Access protected endpoint
    headers = {"Authorization": f"Bearer {token_data['access_token']}"}
    me_response = await client.get(
        "/api/v1/auth/me",
        headers=headers,
    )
    assert me_response.status_code == 200
    user_info = me_response.json()["data"]["user"]
    assert user_info["email"] == user_data["email"]


@pytest.mark.integration
@pytest.mark.asyncio
async def test_complete_document_lifecycle(
    auth_client: AsyncClient,
    test_org: Organization,
    test_user: User,
    sample_pdf_content: bytes,
):
    """Test complete document lifecycle: upload -> process -> search -> delete."""
    # Upload document
    upload_response = await auth_client.post(
        f"/api/v1/organizations/{test_org.id}/documents",
        files={"file": ("test.pdf", sample_pdf_content, "application/pdf")},
    )
    assert upload_response.status_code == 201
    doc_data = upload_response.json()["data"]
    doc_id = doc_data["id"]

    # Get document details
    get_response = await auth_client.get(
        f"/api/v1/organizations/{test_org.id}/documents/{doc_id}",
    )
    assert get_response.status_code == 200

    # List documents
    list_response = await auth_client.get(
        f"/api/v1/organizations/{test_org.id}/documents",
    )
    assert list_response.status_code == 200
    documents = list_response.json()["data"]["items"]
    assert len(documents) >= 1

    # Delete document
    delete_response = await auth_client.delete(
        f"/api/v1/organizations/{test_org.id}/documents/{doc_id}",
    )
    assert delete_response.status_code == 200


@pytest.mark.integration
@pytest.mark.asyncio
async def test_organization_management_flow(
    auth_client: AsyncClient,
    test_user: User,
):
    """Test complete organization management flow."""
    # Create organization
    create_response = await auth_client.post(
        "/api/v1/organizations",
        json={
            "name": "New Test Org",
            "slug": f"new-test-org-{uuid4().hex[:8]}",
        },
    )
    assert create_response.status_code == 201
    org_data = create_response.json()["data"]
    org_id = org_data["id"]

    # Get organization
    get_response = await auth_client.get(
        f"/api/v1/organizations/{org_id}",
    )
    assert get_response.status_code == 200

    # List organizations
    list_response = await auth_client.get(
        "/api/v1/organizations",
    )
    assert list_response.status_code == 200
    orgs = list_response.json()["data"]
    assert len(orgs) >= 1
