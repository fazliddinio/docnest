"""Unit tests for storage service."""

import pytest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.services.storage import StorageService


def test_storage_service_init_local():
    """Test storage service initialization with local storage."""
    with patch("app.services.storage.settings") as mock_settings:
        mock_settings.storage_type = "local"
        mock_settings.storage_local_path = "/tmp/test"
        
        service = StorageService()
        assert service.storage_type == "local"


def test_storage_service_init_s3():
    """Test storage service initialization with S3."""
    with patch("app.services.storage.boto3") as mock_boto3:
        with patch("app.services.storage.settings") as mock_settings:
            mock_settings.storage_type = "s3"
            mock_settings.s3_endpoint = "http://localhost:9000"
            mock_settings.s3_access_key = "test"
            mock_settings.s3_secret_key = "test"
            mock_settings.s3_bucket = "test-bucket"
            
            mock_client = MagicMock()
            mock_boto3.client.return_value = mock_client
            
            service = StorageService()
            assert service.storage_type == "s3"


def test_upload_file_local(tmp_path):
    """Test file upload to local storage."""
    with patch("app.services.storage.settings") as mock_settings:
        mock_settings.storage_type = "local"
        mock_settings.storage_local_path = str(tmp_path)
        
        service = StorageService()
        storage_key = "test/file.txt"
        content = b"test content"
        
        service.upload_file(content, storage_key, "text/plain")
        
        # Verify file exists
        file_path = tmp_path / storage_key
        assert file_path.exists()
        assert file_path.read_bytes() == content


def test_download_file_local(tmp_path):
    """Test file download from local storage."""
    with patch("app.services.storage.settings") as mock_settings:
        mock_settings.storage_type = "local"
        mock_settings.storage_local_path = str(tmp_path)
        
        service = StorageService()
        storage_key = "test/file.txt"
        content = b"test content"
        
        # Create file first
        file_path = tmp_path / storage_key
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(content)
        
        # Download
        result = service.download_file(storage_key)
        assert result == content


def test_delete_file_local(tmp_path):
    """Test file deletion from local storage."""
    with patch("app.services.storage.settings") as mock_settings:
        mock_settings.storage_type = "local"
        mock_settings.storage_local_path = str(tmp_path)
        
        service = StorageService()
        storage_key = "test/file.txt"
        
        # Create file first
        file_path = tmp_path / storage_key
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(b"content")
        assert file_path.exists()
        
        # Delete
        service.delete_file(storage_key)
        assert not file_path.exists()


def test_file_exists_local(tmp_path):
    """Test file existence check for local storage."""
    with patch("app.services.storage.settings") as mock_settings:
        mock_settings.storage_type = "local"
        mock_settings.storage_local_path = str(tmp_path)
        
        service = StorageService()
        storage_key = "test/file.txt"
        
        # File doesn't exist
        assert not service.file_exists(storage_key)
        
        # Create file
        file_path = tmp_path / storage_key
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(b"content")
        
        # File exists
        assert service.file_exists(storage_key)

