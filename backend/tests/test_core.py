"""Tests for core modules (config, security, database).

Tests cover:
- Configuration loading and validation
- Security functions (password hashing, JWT)
- Database session management
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4


class TestSecurityFunctions:
    """Tests for security module functions."""

    def test_hash_password(self):
        """Test password hashing."""
        from app.core.security import hash_password
        
        password = "TestPassword123!"
        hashed = hash_password(password)
        
        assert hashed != password
        assert len(hashed) > 20

    def test_verify_password_correct(self):
        """Test password verification with correct password."""
        from app.core.security import hash_password, verify_password
        
        password = "TestPassword123!"
        hashed = hash_password(password)
        
        assert verify_password(password, hashed) is True

    def test_verify_password_incorrect(self):
        """Test password verification with wrong password."""
        from app.core.security import hash_password, verify_password
        
        hashed = hash_password("CorrectPassword123!")
        
        assert verify_password("WrongPassword123!", hashed) is False

    def test_create_access_token(self):
        """Test access token creation."""
        from app.core.security import create_access_token
        
        user_id = str(uuid4())
        token = create_access_token(data={"sub": user_id})
        
        assert token is not None
        assert isinstance(token, str)
        assert len(token) > 50

    def test_create_access_token_with_expiry(self):
        """Test access token with custom expiry."""
        from app.core.security import create_access_token
        
        user_id = str(uuid4())
        expires = timedelta(hours=1)
        token = create_access_token(data={"sub": user_id}, expires_delta=expires)
        
        assert token is not None

    def test_decode_token(self):
        """Test access token decoding."""
        from app.core.security import create_access_token, decode_token
        
        user_id = str(uuid4())
        token = create_access_token(data={"sub": user_id})
        
        payload = decode_token(token)
        
        assert payload is not None
        assert payload.get("sub") == user_id

    def test_decode_invalid_token(self):
        """Test decoding invalid token."""
        from app.core.security import decode_token
        
        payload = decode_token("invalid.token.here")
        
        assert payload is None

    def test_decode_expired_token(self):
        """Test decoding expired token."""
        from app.core.security import create_access_token, decode_token
        
        user_id = str(uuid4())
        # Create token that's already expired
        token = create_access_token(
            data={"sub": user_id},
            expires_delta=timedelta(seconds=-10),
        )
        
        payload = decode_token(token)
        
        assert payload is None


class TestConfiguration:
    """Tests for application configuration."""

    def test_settings_exist(self):
        """Test settings object exists."""
        from app.core.config import settings
        
        assert settings is not None

    def test_app_name(self):
        """Test app name is set."""
        from app.core.config import settings
        
        assert settings.app_name is not None
        assert len(settings.app_name) > 0

    def test_cors_origins(self):
        """Test CORS origins is a list."""
        from app.core.config import settings
        
        assert isinstance(settings.cors_origins, list)

    def test_allowed_mime_types(self):
        """Test allowed MIME types are set."""
        from app.core.config import settings
        
        assert "application/pdf" in settings.allowed_mime_types

    def test_max_file_size(self):
        """Test max file size is set."""
        from app.core.config import settings
        
        assert settings.max_file_size_mb > 0
        assert settings.max_file_size_bytes == settings.max_file_size_mb * 1024 * 1024


class TestDatabaseSession:
    """Tests for database session management."""

    @pytest.mark.asyncio
    async def test_get_db_yields_session(self):
        """Test get_db yields a session."""
        from app.core.database import get_db
        from sqlalchemy.ext.asyncio import AsyncSession
        
        async for session in get_db():
            assert isinstance(session, AsyncSession)
            break

    @pytest.mark.asyncio
    async def test_base_metadata_exists(self):
        """Test Base metadata is configured."""
        from app.core.database import Base
        
        assert Base.metadata is not None
