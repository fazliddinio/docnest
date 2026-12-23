"""Application configuration using Pydantic Settings."""

import os
from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev_secret_key_change_in_production"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=os.environ.get("ENV_FILE", ".env"),  # the tests set it to nothing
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
    database_pool_timeout_seconds: int = 30
    database_pool_recycle_seconds: int = 1800

    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0")
    redis_max_connections: int = 50
    redis_socket_connect_timeout: float = 2.0
    redis_socket_timeout: float = 2.0

    # Qdrant
    qdrant_url: str = Field(default="http://localhost:6333")
    qdrant_api_key: str | None = None
    qdrant_collection_name: str = "docnest_embeddings_v1"
    qdrant_timeout_seconds: int = 30
    qdrant_grpc_port: int = 6334
    qdrant_prefer_grpc: bool = False

    # Any S3-compatible store; only used when storage_type is "s3"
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
    openai_base_url: str | None = Field(default=None)  # Groq: https://api.groq.com/openai/v1
    openai_embedding_api_key: str | None = Field(default=None)
    openai_embedding_base_url: str | None = Field(default=None)
    embedding_provider: Literal["openai", "local"] = "openai"
    openai_embedding_model: str = "text-embedding-3-large"
    openai_embedding_dimensions: int = 3072
    openai_chat_model: str = "gpt-4-turbo"
    openai_max_connections: int = 100
    openai_max_retries: int = 2
    openai_timeout_seconds: float = 60.0

    # Embedding cache & batching
    embedding_cache_enabled: bool = True
    embedding_cache_ttl_seconds: int = 2592000  # 30 days
    embedding_batch_size: int = 100

    # LLM / RAG response cache (identical query + context hash)
    rag_response_cache_enabled: bool = True
    rag_response_cache_ttl_seconds: int = 3600

    # Semantic search cache (near-duplicate queries via embedding similarity)
    semantic_search_cache_enabled: bool = False
    semantic_search_cache_ttl_seconds: int = 300
    semantic_search_cache_similarity_threshold: float = 0.95
    semantic_search_cache_max_entries: int = 500

    # JWT
    jwt_secret_key: str = Field(default=DEV_JWT_SECRET)
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 30

    # Security
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Only enable behind a proxy that overwrites X-Forwarded-For; otherwise any
    # client can pick its own address and dodge the per-IP rate limit.
    trust_proxy_headers: bool = False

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
    rag_min_relevance_score: float = 0.35
    cohere_api_key: str = ""
    cohere_rerank_model: str = "rerank-english-v3.0"

    # Query rewriting
    query_rewrite_model: str = "gpt-4-turbo"
    query_rewrite_cache_enabled: bool = True

    # RAG generation / context
    rag_context_token_budget: int = 8000
    rag_output_token_reserve: int = 500
    rag_context_safety_margin: int = 200
    rag_max_generation_retries: int = 2

    # Prompt-injection defenses
    injection_output_filter_enabled: bool = True
    injection_strip_hidden_text: bool = True
    rag_allowed_external_domains: list[str] = []

    # Monitoring
    log_level: str = "INFO"
    metrics_cost_tracking_enabled: bool = True

    # Tracing (OpenTelemetry)
    otel_enabled: bool = True
    otel_console_export: bool = False

    # Retries (tenacity)
    retry_max_attempts: int = 3
    retry_min_wait_seconds: float = 0.5
    retry_max_wait_seconds: float = 8.0

    # Celery production settings
    celery_task_max_retries: int = 5
    celery_task_default_retry_delay: int = 60
    celery_dead_letter_queue: str = "docnest.dead_letter"
    celery_parse_time_limit: int = 1800
    celery_index_time_limit: int = 3600

    # Model pricing (USD per 1K tokens) for cost metrics
    llm_pricing_per_1k_tokens: dict[str, dict[str, float]] = Field(
        default_factory=lambda: {
            "gpt-4-turbo": {"input": 0.01, "output": 0.03},
            "gpt-4o": {"input": 0.005, "output": 0.015},
            "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
            "text-embedding-3-large": {"input": 0.00013, "output": 0.0},
            "text-embedding-3-small": {"input": 0.00002, "output": 0.0},
        },
        validation_alias="LLM_PRICING_PER_1K_TOKENS",
    )

    @model_validator(mode="after")
    def _reject_dev_secrets_in_production(self) -> "Settings":
        """Refuse to start in production with credentials that are public in this repo."""
        if self.environment != "production":
            return self
        if self.jwt_secret_key.startswith("dev_secret") or len(self.jwt_secret_key) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be a unique value of 32+ characters in production"
            )
        if self.storage_type == "s3" and "minioadmin" in (self.s3_access_key, self.s3_secret_key):
            raise ValueError("Default MinIO credentials are not allowed in production")
        return self

    @property
    def max_file_size_bytes(self) -> int:
        """Get max file size in bytes."""
        return self.max_file_size_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
