"""Qdrant vector database service."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from qdrant_client import QdrantClient, models

from app.core.config import settings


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
    categories: list[str] | None = None
    uploaded_by_user_ids: list[UUID] | None = None
    tags: list[str] | None = None
    mime_types: list[str] | None = None
    created_after: datetime | None = None
    created_before: datetime | None = None


class QdrantService:
    """Service for Qdrant vector database operations."""

    def __init__(self):
        self.client = QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
            timeout=30,
        )
        self.collection_name = settings.qdrant_collection_name
        self.vector_size = settings.openai_embedding_dimensions

    def ensure_collection(self) -> None:
        collections = self.client.get_collections().collections
        collection_names = [c.name for c in collections]

        if self.collection_name not in collection_names:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=self.vector_size,
                    distance=models.Distance.COSINE,
                ),
            )

        for field_name in (
            "org_id",
            "doc_id",
            "category",
            "uploaded_by_user_id",
            "mime_type",
            "created_at",
        ):
            try:
                self.client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
            except Exception:
                pass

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
            effective_doc_ids = payload_filter.doc_ids if not doc_ids else doc_ids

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
                        match=models.MatchAny(any=payload_filter.categories),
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
                for tag in payload_filter.tags:
                    must_conditions.append(
                        models.FieldCondition(
                            key="tags",
                            match=models.MatchValue(value=tag),
                        )
                    )
            if payload_filter.created_after:
                must_conditions.append(
                    models.FieldCondition(
                        key="created_at",
                        range=models.Range(gte=payload_filter.created_after.isoformat()),
                    )
                )
            if payload_filter.created_before:
                must_conditions.append(
                    models.FieldCondition(
                        key="created_at",
                        range=models.Range(lte=payload_filter.created_before.isoformat()),
                    )
                )

        return models.Filter(must=must_conditions)

    def upsert_vectors(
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
            for chunk_id, vector, payload in zip(chunk_ids, vectors, payloads)
        ]

        batch_size = 100
        for i in range(0, len(points), batch_size):
            batch = points[i : i + batch_size]
            self.client.upsert(
                collection_name=self.collection_name,
                points=batch,
            )

    def search(
        self,
        query_vector: list[float],
        org_id: UUID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        score_threshold: float = 0.0,
        payload_filter: PayloadFilterParams | None = None,
    ) -> list[VectorSearchResult]:
        filter_condition = self._build_filter(org_id, doc_ids, payload_filter)

        results = self.client.search(
            collection_name=self.collection_name,
            query_vector=query_vector,
            query_filter=filter_condition,
            limit=limit,
            score_threshold=score_threshold,
        )

        return [
            VectorSearchResult(
                chunk_id=UUID(r.id),
                score=r.score,
                payload=r.payload or {},
            )
            for r in results
        ]

    def delete_by_doc_id(self, doc_id: UUID, org_id: UUID) -> None:
        self.client.delete(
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

    def delete_by_chunk_ids(self, chunk_ids: list[UUID]) -> None:
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.PointIdsList(
                points=[str(c) for c in chunk_ids],
            ),
        )

    def get_collection_info(self) -> dict[str, Any]:
        info = self.client.get_collection(self.collection_name)
        return {
            "name": self.collection_name,
            "vectors_count": info.vectors_count,
            "points_count": info.points_count,
            "status": info.status.value,
        }


qdrant_service = QdrantService()
