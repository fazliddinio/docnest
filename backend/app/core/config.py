"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "DocNest"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = Field(default=False)
    api_v1_prefix: str = "/api/v1"
    
    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    
    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://docnest:dev_password@localhost:5432/docnest"
    )
    database_pool_size: int = 20
    database_max_overflow: int = 10
    
    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0")
    
    # Qdrant
    qdrant_url: str = Field(default="http://localhost:6333")
    qdrant_api_key: str | None = None
    qdrant_collection_name: str = "docnest_embeddings_v1"
    
    # S3 / MinIO
    s3_endpoint: str = Field(default="http://localhost:9000")
    s3_access_key: str = Field(default="minioadmin")
    s3_secret_key: str = Field(default="minioadmin")
    s3_bucket: str = Field(default="docnest-documents")
    s3_region: str = "us-east-1"
    
    # Storage
    storage_type: Literal["s3", "local"] = "local"
    storage_local_path: str = "uploads"
    
    # OpenAI
    openai_api_key: str = Field(default="")
    openai_base_url: str | None = Field(default=None)  # OpenRouter: https://openrouter.ai/api/v1
    openai_embedding_model: str = "text-embedding-3-large"
    openai_embedding_dimensions: int = 3072
    openai_chat_model: str = "gpt-4-turbo"
    
    # JWT
    jwt_secret_key: str = Field(default="dev_secret_key_change_in_production")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 30
    
    # Security
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    
    # Rate Limiting
    rate_limit_per_minute: int = 100
    
    # File Upload
    max_file_size_mb: int = 100
    allowed_mime_types: list[str] = [
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/plain",
    ]
    
    # Chunking
    chunk_target_size_tokens: int = 800
    chunk_max_size_tokens: int = 1000
    chunk_overlap_tokens: int = 200
    chunk_min_size_tokens: int = 100

    # Ingestion limits (backpressure)
    ingestion_max_pdf_pages: int = 500
    ingestion_max_xlsx_rows_per_sheet: int = 5000
    ingestion_xlsx_row_group_size: int = 50
    ingestion_pdf_min_text_chars: int = 30  # below → flagged needs_ocr

    # Search / retrieval
    search_rrf_k: int = 60
    search_retrieve_limit: int = 40
    search_rerank_output_k: int = 8
    search_reranker: Literal["none", "lexical", "cohere"] = "lexical"
    search_semantic_score_threshold: float = 0.0
    search_min_score_threshold: float = 0.35
    rag_min_relevance_score: float = 1.0
    cohere_api_key: str = ""
    cohere_rerank_model: str = "rerank-english-v3.0"

    # Query rewriting
    query_rewrite_model: str = "gpt-4-turbo"
    query_rewrite_cache_enabled: bool = True
    
    # Monitoring
    sentry_dsn: str | None = None
    log_level: str = "INFO"
    
    @computed_field
    @property
    def max_file_size_bytes(self) -> int:
        """Get max file size in bytes."""
        return self.max_file_size_mb * 1024 * 1024
    
    @computed_field
    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
