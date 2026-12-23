"""Qdrant vector database service (async-first with sync shims for Celery)."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import UUID

from qdrant_client import AsyncQdrantClient, QdrantClient, models
from qdrant_client.http.exceptions import UnexpectedResponse

from app.core.config import settings
from app.services.async_io import run_in_worker_loop

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime


@dataclass
class VectorSearchResult:
    """Result from vector search."""

    chunk_id: UUID
    score: float
    payload: dict[str, Any]


@dataclass
class PayloadFilterParams:
    """Metadata filters pushed down to Qdrant payload indexes."""

    doc_ids: list[UUID] | None = None
    categories: Sequence[str] | None = None
    uploaded_by_user_ids: list[UUID] | None = None
    tags: list[str] | None = None
    mime_types: list[str] | None = None
    created_after: datetime | None = None
    created_before: datetime | None = None


class QdrantService:
    """Service for Qdrant vector database operations."""

    def __init__(self) -> None:
        self.collection_name = settings.qdrant_collection_name
        self.vector_size = settings.openai_embedding_dimensions
        self._async_client: AsyncQdrantClient | None = None
        self._sync_client: QdrantClient | None = None

    @property
    def client(self) -> QdrantClient:
        """Sync client for legacy callers/tests (prefer async methods in async code)."""
        if self._sync_client is None:
            self._sync_client = QdrantClient(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key,
                timeout=settings.qdrant_timeout_seconds,
                grpc_port=settings.qdrant_grpc_port,
                prefer_grpc=settings.qdrant_prefer_grpc,
                check_compatibility=False,
            )
        return self._sync_client

    def _async(self) -> AsyncQdrantClient:
        if self._async_client is None:
            self._async_client = AsyncQdrantClient(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key,
                timeout=settings.qdrant_timeout_seconds,
                grpc_port=settings.qdrant_grpc_port,
                prefer_grpc=settings.qdrant_prefer_grpc,
                check_compatibility=False,
            )
        return self._async_client

    def _build_filter(
        self,
        org_id: UUID,
        doc_ids: list[UUID] | None = None,
        payload_filter: PayloadFilterParams | None = None,
    ) -> models.Filter:
        must_conditions: list[models.Condition] = [
            models.FieldCondition(
                key="org_id",
                match=models.MatchValue(value=str(org_id)),
            )
        ]

        effective_doc_ids = doc_ids
        if payload_filter and payload_filter.doc_ids:
            effective_doc_ids = doc_ids if doc_ids else payload_filter.doc_ids

        if effective_doc_ids:
            must_conditions.append(
                models.FieldCondition(
                    key="doc_id",
                    match=models.MatchAny(any=[str(d) for d in effective_doc_ids]),
                )
            )

        if payload_filter:
            if payload_filter.categories:
                must_conditions.append(
                    models.FieldCondition(
                        key="category",
                        match=models.MatchAny(any=[str(c) for c in payload_filter.categories]),
                    )
                )
            if payload_filter.uploaded_by_user_ids:
                must_conditions.append(
                    models.FieldCondition(
                        key="uploaded_by_user_id",
                        match=models.MatchAny(
                            any=[str(u) for u in payload_filter.uploaded_by_user_ids]
                        ),
                    )
                )
            if payload_filter.mime_types:
                must_conditions.append(
                    models.FieldCondition(
                        key="mime_type",
                        match=models.MatchAny(any=payload_filter.mime_types),
                    )
                )
            if payload_filter.tags:
                # Any of the tags, same as the keyword half of hybrid search
                must_conditions.append(
                    models.FieldCondition(
                        key="tags",
                        match=models.MatchAny(any=payload_filter.tags),
                    )
                )
            if payload_filter.created_after:
                must_conditions.append(
                    models.FieldCondition(
                        key="created_at",
                        range=models.DatetimeRange(gte=payload_filter.created_after),
                    )
                )
            if payload_filter.created_before:
                must_conditions.append(
                    models.FieldCondition(
                        key="created_at",
                        range=models.DatetimeRange(lte=payload_filter.created_before),
                    )
                )

        return models.Filter(must=must_conditions)

    async def ensure_collection(self) -> None:
        client = self._async()
        collections = (await client.get_collections()).collections
        collection_names = [c.name for c in collections]

        if self.collection_name not in collection_names:
            await client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=self.vector_size,
                    distance=models.Distance.COSINE,
                ),
            )

        keyword = models.PayloadSchemaType.KEYWORD
        for field_name, schema in (
            ("org_id", keyword),
            ("doc_id", keyword),
            ("category", keyword),
            ("uploaded_by_user_id", keyword),
            ("mime_type", keyword),
            ("tags", keyword),
            ("created_at", models.PayloadSchemaType.DATETIME),
        ):
            with contextlib.suppress(Exception):
                await client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=schema,
                )

    def ensure_collection_sync(self) -> None:
        """Sync shim for Celery tasks outside an event loop."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            run_in_worker_loop(self.ensure_collection())
            return
        raise RuntimeError(
            "ensure_collection_sync called from async context; use ensure_collection()"
        )

    async def upsert_vectors(
        self,
        chunk_ids: list[UUID],
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
    ) -> None:
        points = [
            models.PointStruct(
                id=str(chunk_id),
                vector=vector,
                payload=payload,
            )
            for chunk_id, vector, payload in zip(chunk_ids, vectors, payloads, strict=False)
        ]

        batch_size = settings.embedding_batch_size
        client = self._async()
        for i in range(0, len(points), batch_size):
            batch = points[i : i + batch_size]
            await client.upsert(
                collection_name=self.collection_name,
                points=batch,
            )

    async def search(
        self,
        query_vector: list[float],
        org_id: UUID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        score_threshold: float = 0.0,
        payload_filter: PayloadFilterParams | None = None,
    ) -> list[VectorSearchResult]:
        filter_condition = self._build_filter(org_id, doc_ids, payload_filter)
        client = self._async()

        try:
            response = await client.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                query_filter=filter_condition,
                limit=limit,
                score_threshold=score_threshold or None,
            )
        except (UnexpectedResponse, ValueError) as exc:
            # The collection is created when the first document is indexed; until then
            # a search has no results rather than an error. (The in-memory client used in
            # tests and evals raises ValueError where the server answers 404.)
            if getattr(exc, "status_code", None) == 404 or "not found" in str(exc):
                return []
            raise

        return [
            VectorSearchResult(
                chunk_id=UUID(str(r.id)),
                score=r.score,
                payload=r.payload or {},
            )
            for r in response.points
        ]

    async def delete_by_doc_id(self, doc_id: UUID, org_id: UUID) -> None:
        client = self._async()
        await client.delete(
            collection_name=self.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="doc_id",
                            match=models.MatchValue(value=str(doc_id)),
                        ),
                        models.FieldCondition(
                            key="org_id",
                            match=models.MatchValue(value=str(org_id)),
                        ),
                    ]
                )
            ),
        )

    async def delete_by_chunk_ids(self, chunk_ids: list[UUID]) -> None:
        client = self._async()
        await client.delete(
            collection_name=self.collection_name,
            points_selector=models.PointIdsList(
                points=[str(c) for c in chunk_ids],
            ),
        )

    async def get_collection_info(self) -> dict[str, Any]:
        client = self._async()
        info = await client.get_collection(self.collection_name)
        return {
            "name": self.collection_name,
            "points_count": info.points_count,
            "status": info.status.value,
        }

    # ── Sync shims (Celery worker threads) ───────────────────────────────

    def delete_by_doc_id_sync(self, doc_id: UUID, org_id: UUID) -> None:
        run_in_worker_loop(self.delete_by_doc_id(doc_id, org_id))

    def upsert_vectors_sync(
        self,
        chunk_ids: list[UUID],
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
    ) -> None:
        run_in_worker_loop(self.upsert_vectors(chunk_ids, vectors, payloads))


qdrant_service = QdrantService()
