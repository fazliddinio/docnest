"""Tests for authentication API endpoints.

Tests cover:
- User registration (success, validation, conflicts)
- User login (success, invalid credentials, inactive user)
- Token refresh
- Current user info
- Profile update
- Password change
"""

from httpx import AsyncClient


class TestUserRegistration:
    """Tests for POST /api/v1/auth/register."""

    async def test_register_success(self, client: AsyncClient, user_data: dict):
        """Test successful user registration creates user and org."""
        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert data["data"]["user"]["email"] == user_data["email"]
        assert data["data"]["organization"]["name"] == user_data["organization_name"]
        assert "tokens" in data["data"]
        assert "access_token" in data["data"]["tokens"]
        assert "refresh_token" in data["data"]["tokens"]

    async def test_register_weak_password_too_short(self, client: AsyncClient, user_data: dict):
        """Test registration fails with password under 12 chars."""
        user_data["password"] = "Short1!"
        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 422

    async def test_register_weak_password_no_uppercase(self, client: AsyncClient, user_data: dict):
        """Test registration fails without uppercase letter."""
        user_data["password"] = "nouppercase123!@#"
        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 422

    async def test_register_weak_password_no_number(self, client: AsyncClient, user_data: dict):
        """Test registration fails without number."""
        user_data["password"] = "NoNumbersHere!@#"
        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 422

    async def test_register_weak_password_no_special(self, client: AsyncClient, user_data: dict):
        """Test registration fails without special character."""
        user_data["password"] = "NoSpecialChars123"
        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 422

    async def test_register_duplicate_email(self, client: AsyncClient, user_data: dict):
        """Test registration fails for existing email."""
        await client.post("/api/v1/auth/register", json=user_data)

        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 409
        assert "already" in response.json()["detail"].lower()

    async def test_register_invalid_email(self, client: AsyncClient, user_data: dict):
        """Test registration fails with invalid email format."""
        user_data["email"] = "not-an-email"
        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 422

    async def test_register_missing_org_name(self, client: AsyncClient, user_data: dict):
        """Test registration fails without organization name."""
        del user_data["organization_name"]
        response = await client.post("/api/v1/auth/register", json=user_data)

        assert response.status_code == 422


class TestUserLogin:
    """Tests for POST /api/v1/auth/login."""

    async def test_login_success(self, client: AsyncClient, user_data: dict):
        """Test successful login returns tokens."""
        # First register
        await client.post("/api/v1/auth/register", json=user_data)

        # Then login
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": user_data["email"],
                "password": user_data["password"],
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "access_token" in data["data"]["tokens"]
        assert "refresh_token" in data["data"]["tokens"]

    async def test_login_wrong_password(self, client: AsyncClient, user_data: dict):
        """Test login fails with incorrect password."""
        await client.post("/api/v1/auth/register", json=user_data)

        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": user_data["email"],
                "password": "WrongPassword123!@#",
            },
        )

        assert response.status_code == 401

    async def test_login_nonexistent_user(self, client: AsyncClient):
        """Test login fails for non-existent user."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "nobody@example.com",
                "password": "AnyPassword123!@#",
            },
        )

        assert response.status_code == 401

    async def test_login_inactive_user(
        self, client: AsyncClient, test_db, create_user, user_password: str
    ):
        """Test login fails for inactive user."""
        await create_user(email="inactive@test.com", is_active=False)

        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "inactive@test.com",
                "password": user_password,
            },
        )

        assert response.status_code == 401


class TestTokenRefresh:
    """Tests for POST /api/v1/auth/refresh."""

    async def test_refresh_success(self, client: AsyncClient, user_data: dict):
        """Test token refresh returns new access token."""
        reg_response = await client.post("/api/v1/auth/register", json=user_data)
        refresh_token = reg_response.json()["data"]["tokens"]["refresh_token"]

        response = await client.post(
            "/api/v1/auth/refresh",
            json={
                "refresh_token": refresh_token,
            },
        )

        assert response.status_code == 200
        assert "access_token" in response.json()["data"]

    async def test_refresh_invalid_token(self, client: AsyncClient):
        """Test refresh fails with invalid token."""
        response = await client.post(
            "/api/v1/auth/refresh",
            json={
                "refresh_token": "invalid-token",
            },
        )

        assert response.status_code == 401


class TestCurrentUser:
    """Tests for GET /api/v1/auth/me."""

    async def test_me_authenticated(self, auth_client: AsyncClient, test_user):
        """Test /me returns current user info."""
        response = await auth_client.get("/api/v1/auth/me")

        assert response.status_code == 200
        data = response.json()
        assert data["data"]["user"]["email"] == test_user.email
        assert "organizations" in data["data"]

    async def test_me_unauthenticated(self, client: AsyncClient):
        """Test /me fails without auth."""
        response = await client.get("/api/v1/auth/me")

        assert response.status_code == 401


class TestProfileUpdate:
    """Tests for PUT /api/v1/auth/me."""

    async def test_update_profile_success(self, auth_client: AsyncClient):
        """Test profile update changes name."""
        response = await auth_client.put(
            "/api/v1/auth/me",
            json={
                "name": "Updated Name",
            },
        )

        assert response.status_code == 200
        assert response.json()["data"]["name"] == "Updated Name"

    async def test_update_profile_invalid_name(self, auth_client: AsyncClient):
        """Test profile update fails with empty name."""
        response = await auth_client.put(
            "/api/v1/auth/me",
            json={
                "name": "",
            },
        )

        assert response.status_code == 422


class TestPasswordChange:
    """Tests for POST /api/v1/auth/change-password."""

    async def test_change_password_success(self, auth_client: AsyncClient, user_password: str):
        """Test password change with valid credentials."""
        response = await auth_client.post(
            "/api/v1/auth/change-password",
            json={
                "current_password": user_password,
                "new_password": "NewSecurePass123!@#",
            },
        )

        assert response.status_code == 200

    async def test_change_password_wrong_current(self, auth_client: AsyncClient):
        """Test password change fails with wrong current password."""
        response = await auth_client.post(
            "/api/v1/auth/change-password",
            json={
                "current_password": "WrongPassword123!@#",
                "new_password": "NewSecurePass123!@#",
            },
        )

        assert response.status_code == 400

    async def test_change_password_weak_new(self, auth_client: AsyncClient, user_password: str):
        """Test password change fails with weak new password."""
        response = await auth_client.post(
            "/api/v1/auth/change-password",
            json={
                "current_password": user_password,
                "new_password": "weak",
            },
        )

        assert response.status_code == 422
