"""Qdrant vector database service."""

from dataclasses import dataclass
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


class QdrantService:
    """Service for Qdrant vector database operations."""
    
    def __init__(self):
        """Initialize the Qdrant client."""
        self.client = QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
            timeout=30,
        )
        self.collection_name = settings.qdrant_collection_name
        self.vector_size = settings.openai_embedding_dimensions
    
    def ensure_collection(self) -> None:
        """Create collection if it doesn't exist."""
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
            
            # Create payload indexes for filtering
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name="org_id",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name="doc_id",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
    
    def upsert_vectors(
        self,
        chunk_ids: list[UUID],
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
    ) -> None:
        """Upsert vectors with payloads.
        
        Args:
            chunk_ids: List of chunk IDs.
            vectors: List of embedding vectors.
            payloads: List of payload dicts.
        """
        points = [
            models.PointStruct(
                id=str(chunk_id),
                vector=vector,
                payload=payload,
            )
            for chunk_id, vector, payload in zip(chunk_ids, vectors, payloads)
        ]
        
        # Upsert in batches of 100
        batch_size = 100
        for i in range(0, len(points), batch_size):
            batch = points[i:i + batch_size]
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
    ) -> list[VectorSearchResult]:
        """Search for similar vectors with org_id filter.
        
        CRITICAL: Always filters by org_id for multi-tenancy.
        
        Args:
            query_vector: The query embedding vector.
            org_id: Organization ID to filter by (REQUIRED).
            limit: Maximum number of results.
            doc_ids: Optional list of document IDs to filter by.
            score_threshold: Minimum score threshold.
            
        Returns:
            List of search results.
        """
        # Build filter conditions
        must_conditions = [
            models.FieldCondition(
                key="org_id",
                match=models.MatchValue(value=str(org_id)),
            )
        ]
        
        if doc_ids:
            must_conditions.append(
                models.FieldCondition(
                    key="doc_id",
                    match=models.MatchAny(any=[str(d) for d in doc_ids]),
                )
            )
        
        filter_condition = models.Filter(must=must_conditions)
        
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
        """Delete all vectors for a document within an organization.
        
        Args:
            doc_id: Document ID to delete vectors for.
            org_id: Organization ID (REQUIRED for multi-tenancy).
        """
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
        """Delete vectors by chunk IDs.
        
        Args:
            chunk_ids: List of chunk IDs to delete.
        """
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=models.PointIdsList(
                points=[str(c) for c in chunk_ids],
            ),
        )
    
    def get_collection_info(self) -> dict[str, Any]:
        """Get collection statistics.
        
        Returns:
            Collection info dict.
        """
        info = self.client.get_collection(self.collection_name)
        return {
            "name": self.collection_name,
            "vectors_count": info.vectors_count,
            "points_count": info.points_count,
            "status": info.status.value,
        }


# Singleton instance
qdrant_service = QdrantService()
