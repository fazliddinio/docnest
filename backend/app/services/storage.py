"""S3/MinIO and Local storage service."""

import io
import os
import shutil
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import settings
from app.services.tenant import assert_storage_key_belongs_to_org


class StorageService:
    """Service for object storage operations (S3 or Local)."""

    def __init__(self):
        """Initialize storage backend."""
        self.storage_type = settings.storage_type
        
        if self.storage_type == "s3":
            self.client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                region_name=settings.s3_region,
                config=Config(signature_version="s3v4"),
            )
            self.bucket = settings.s3_bucket
        else:
            # Local storage
            self.base_path = Path(settings.storage_local_path)
            self.base_path.mkdir(parents=True, exist_ok=True)

    def upload_file(
        self,
        file_content: bytes,
        storage_key: str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload a file.
        
        Args:
            file_content: The file content as bytes.
            storage_key: The object key / file path.
            content_type: The MIME type of the file.
            
        Returns:
            The storage key of the uploaded file.
        """
        if self.storage_type == "s3":
            self.client.put_object(
                Bucket=self.bucket,
                Key=storage_key,
                Body=file_content,
                ContentType=content_type,
            )
        else:
            # Local storage
            file_path = self.base_path / storage_key
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "wb") as f:
                f.write(file_content)
                
        return storage_key

    def download_file(self, storage_key: str, org_id: UUID | None = None) -> bytes:
        """Download a file.
        
        Args:
            storage_key: The object key / file path.
            org_id: When set, verify the key belongs to this organization.
            
        Returns:
            The file content as bytes.
            
        Raises:
            FileNotFoundError: If the file doesn't exist.
            PermissionError: If org_id is set and the key is not org-scoped.
        """
        if org_id is not None:
            assert_storage_key_belongs_to_org(storage_key, org_id)
        if self.storage_type == "s3":
            try:
                response = self.client.get_object(
                    Bucket=self.bucket,
                    Key=storage_key,
                )
                return response["Body"].read()
            except ClientError as e:
                if e.response["Error"]["Code"] == "NoSuchKey":
                    raise FileNotFoundError(f"File not found: {storage_key}")
                raise
        else:
            # Local storage
            file_path = self.base_path / storage_key
            if not file_path.exists():
                raise FileNotFoundError(f"File not found: {storage_key}")
            with open(file_path, "rb") as f:
                return f.read()

    def delete_file(self, storage_key: str, org_id: UUID | None = None) -> bool:
        """Delete a file.
        
        Args:
            storage_key: The object key / file path.
            org_id: When set, verify the key belongs to this organization.
            
        Returns:
            True if deleted successfully.
            
        Raises:
            PermissionError: If org_id is set and the key is not org-scoped.
        """
        if org_id is not None:
            assert_storage_key_belongs_to_org(storage_key, org_id)
        if self.storage_type == "s3":
            try:
                self.client.delete_object(
                    Bucket=self.bucket,
                    Key=storage_key,
                )
                return True
            except ClientError:
                return False
        else:
            # Local storage
            file_path = self.base_path / storage_key
            if file_path.exists():
                try:
                    file_path.unlink()
                    # Try to remove empty parent directories
                    try:
                        file_path.parent.rmdir()
                    except OSError:
                        pass # Directory not empty
                    return True
                except OSError:
                    return False
            return False

    def file_exists(self, storage_key: str) -> bool:
        """Check if a file exists.
        
        Args:
            storage_key: The object key / file path.
            
        Returns:
            True if the file exists.
        """
        if self.storage_type == "s3":
            try:
                self.client.head_object(
                    Bucket=self.bucket,
                    Key=storage_key,
                )
                return True
            except ClientError:
                return False
        else:
            # Local storage
            return (self.base_path / storage_key).exists()

    def get_presigned_url(
        self,
        storage_key: str,
        expires_in: int = 3600,
    ) -> str:
        """Generate a URL for downloading a file.
        
        Args:
            storage_key: The object key / file path.
            expires_in: URL expiration time in seconds (S3 only).
            
        Returns:
            The URL.
        """
        if self.storage_type == "s3":
            return self.client.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": storage_key,
                },
                ExpiresIn=expires_in,
            )
        else:
            # Local storage - return direct API URL for download
            # Assumption: backend has an endpoint to serve these files or will implement one
            # For now, return a placeholder or relative path that frontend might use
            # But documents.py doesn't seem to use this method for serving simple downloads yet?
            # Actually, `get_presigned_url` is usually for private S3 access.
            # Local files would typically be served via a static mount or a specific endpoint.
            # Given the current scope, we'll return a path that might be served if we add a route.
            return f"/api/v1/files/{storage_key}"


# Singleton instance
storage_service = StorageService()
