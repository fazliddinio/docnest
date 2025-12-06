"""Tests for organization API endpoints.

Tests cover:
- Organization CRUD operations
- Member management (invite, update role, remove)
- Organization statistics
- Permission-based access control
"""

import pytest
from httpx import AsyncClient
from uuid import uuid4

from app.models.organization import OrgRole


class TestOrganizationList:
    """Tests for GET /api/v1/organizations."""

    async def test_list_organizations(
        self, auth_client: AsyncClient, test_org
    ):
        """Test listing user's organizations."""
        response = await auth_client.get("/api/v1/organizations")
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["data"]["items"]) >= 1
        org_names = [o["name"] for o in data["data"]["items"]]
        assert test_org.name in org_names

    async def test_list_organizations_unauthenticated(self, client: AsyncClient):
        """Test listing requires authentication."""
        response = await client.get("/api/v1/organizations")
        
        assert response.status_code == 401


class TestOrganizationCreate:
    """Tests for POST /api/v1/organizations."""

    async def test_create_organization(self, auth_client: AsyncClient):
        """Test creating a new organization."""
        response = await auth_client.post("/api/v1/organizations", json={
            "name": "New Test Org",
        })
        
        assert response.status_code == 201
        data = response.json()
        assert data["data"]["name"] == "New Test Org"
        assert data["data"]["role"] == "owner"

    async def test_create_organization_with_slug(self, auth_client: AsyncClient):
        """Test creating org with custom slug."""
        response = await auth_client.post("/api/v1/organizations", json={
            "name": "Slugged Org",
            "slug": "my-custom-slug",
        })
        
        assert response.status_code == 201
        assert response.json()["data"]["slug"] == "my-custom-slug"

    async def test_create_organization_slug_collision(
        self, auth_client: AsyncClient
    ):
        """Test slug collision handling generates unique slug."""
        await auth_client.post("/api/v1/organizations", json={
            "name": "Collision Test",
            "slug": "collision-slug",
        })
        
        response = await auth_client.post("/api/v1/organizations", json={
            "name": "Collision Test 2",
            "slug": "collision-slug",
        })
        
        assert response.status_code == 201
        # Should have modified the slug
        assert response.json()["data"]["slug"] != "collision-slug"


class TestOrganizationGet:
    """Tests for GET /api/v1/organizations/{org_id}."""

    async def test_get_organization(
        self, auth_client: AsyncClient, test_org
    ):
        """Test getting organization details."""
        response = await auth_client.get(f"/api/v1/organizations/{test_org.id}")
        
        assert response.status_code == 200
        assert response.json()["data"]["id"] == str(test_org.id)

    async def test_get_organization_not_member(
        self, client: AsyncClient, test_org, create_user
    ):
        """Test non-member cannot access org."""
        from app.core.security import create_access_token
        
        other_user = await create_user()
        token = create_access_token(data={"sub": str(other_user.id)})
        
        response = await client.get(
            f"/api/v1/organizations/{test_org.id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        
        assert response.status_code == 403


class TestOrganizationStats:
    """Tests for GET /api/v1/organizations/{org_id}/dashboard-stats."""

    async def test_get_stats(
        self, auth_client: AsyncClient, test_org, test_document
    ):
        """Test getting organization statistics."""
        response = await auth_client.get(
            f"/api/v1/organizations/{test_org.id}/dashboard-stats"
        )
        
        assert response.status_code == 200
        data = response.json()["data"]
        assert "document_count" in data
        assert "storage_used_bytes" in data
        assert "member_count" in data


class TestMemberManagement:
    """Tests for member management endpoints."""

    async def test_list_members(
        self, auth_client: AsyncClient, test_org
    ):
        """Test listing organization members."""
        response = await auth_client.get(
            f"/api/v1/organizations/{test_org.id}/members"
        )
        
        assert response.status_code == 200
        assert len(response.json()["data"]["items"]) >= 1

    async def test_invite_existing_user(
        self, auth_client: AsyncClient, test_org, create_user
    ):
        """Test inviting an existing user to org."""
        new_user = await create_user(email="invite@test.com")
        
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/members/invite",
            json={"email": "invite@test.com", "role": "member"},
        )
        
        assert response.status_code in [200, 201]

    async def test_invite_nonexistent_user(
        self, auth_client: AsyncClient, test_org
    ):
        """Test inviting non-existent user fails."""
        response = await auth_client.post(
            f"/api/v1/organizations/{test_org.id}/members/invite",
            json={"email": "nobody@nowhere.com", "role": "member"},
        )
        
        assert response.status_code == 404

    async def test_update_member_role(
        self, auth_client: AsyncClient, test_db, test_org, create_user
    ):
        """Test updating a member's role."""
        from app.models.organization import OrganizationMembership
        from datetime import datetime, timezone
        
        member = await create_user(email="member@test.com")
        membership = OrganizationMembership(
            id=uuid4(),
            org_id=test_org.id,
            user_id=member.id,
            role=OrgRole.MEMBER,
            invitation_accepted_at=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        test_db.add(membership)
        await test_db.commit()
        
        response = await auth_client.patch(
            f"/api/v1/organizations/{test_org.id}/members/{member.id}/role",
            json={"role": "admin"},
        )
        
        assert response.status_code == 200
        assert response.json()["data"]["role"] == "admin"

    async def test_cannot_set_owner_role(
        self, auth_client: AsyncClient, test_db, test_org, create_user
    ):
        """Test cannot promote to owner via role update."""
        from app.models.organization import OrganizationMembership
        from datetime import datetime, timezone
        
        member = await create_user(email="member2@test.com")
        membership = OrganizationMembership(
            id=uuid4(),
            org_id=test_org.id,
            user_id=member.id,
            role=OrgRole.MEMBER,
            invitation_accepted_at=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        test_db.add(membership)
        await test_db.commit()
        
        response = await auth_client.patch(
            f"/api/v1/organizations/{test_org.id}/members/{member.id}/role",
            json={"role": "owner"},
        )
        
        assert response.status_code == 422  # Schema validation error

    async def test_remove_member(
        self, auth_client: AsyncClient, test_db, test_org, create_user
    ):
        """Test removing a member from org."""
        from app.models.organization import OrganizationMembership
        from datetime import datetime, timezone
        
        member = await create_user(email="remove@test.com")
        membership = OrganizationMembership(
            id=uuid4(),
            org_id=test_org.id,
            user_id=member.id,
            role=OrgRole.MEMBER,
            invitation_accepted_at=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        test_db.add(membership)
        await test_db.commit()
        
        response = await auth_client.delete(
            f"/api/v1/organizations/{test_org.id}/members/{member.id}"
        )
        
        assert response.status_code == 204

    async def test_cannot_remove_owner(
        self, auth_client: AsyncClient, test_org, test_user
    ):
        """Test cannot remove the owner."""
        response = await auth_client.delete(
            f"/api/v1/organizations/{test_org.id}/members/{test_user.id}"
        )
        
        assert response.status_code == 400


class TestUsageEndpoint:
    """Tests for GET /api/v1/organizations/{org_id}/usage/current."""

    async def test_get_usage(
        self, auth_client: AsyncClient, test_org
    ):
        """Test getting current usage metrics."""
        response = await auth_client.get(
            f"/api/v1/organizations/{test_org.id}/usage/current"
        )
        
        assert response.status_code == 200
        data = response.json()["data"]
        assert "period" in data
        assert "plan" in data
        assert "usage" in data
        assert "costs" in data
