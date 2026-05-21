"""Search service for semantic, keyword, and hybrid search."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentChunk
from app.models.logs import SearchMode
from app.services.embeddings import embeddings_service
from app.services.qdrant import qdrant_service


@dataclass
class SearchResultItem:
    """Individual search result."""
    
    chunk_id: UUID
    doc_id: UUID
    score: float
    text: str
    page_number: int | None
    section_heading: str | None
    is_table: bool
    document_filename: str
    document_category: str | None


class SearchService:
    """Service for document search operations."""
    
    async def semantic_search(
        self,
        query: str,
        org_id: UUID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        db: AsyncSession | None = None,
    ) -> list[SearchResultItem]:
        """Perform semantic search using vector similarity.
        
        Args:
            query: The search query.
            org_id: Organization ID (for multi-tenancy).
            limit: Maximum number of results.
            doc_ids: Optional filter by document IDs.
            db: Database session for fetching document info.
            
        Returns:
            List of search results ordered by relevance.
        """
        # Generate query embedding
        query_embedding = await embeddings_service.embed_text(query)
        
        # Search in Qdrant
        results = qdrant_service.search(
            query_vector=query_embedding,
            org_id=org_id,
            limit=limit,
            doc_ids=doc_ids,
        )
        
        if not results or not db:
            return []
        
        # Fetch chunk and document details
        chunk_ids = [r.chunk_id for r in results]
        result = await db.execute(
            select(DocumentChunk, Document)
            .join(Document, DocumentChunk.doc_id == Document.id)
            .where(DocumentChunk.id.in_(chunk_ids))
            .where(DocumentChunk.org_id == org_id)
            .where(Document.deleted_at.is_(None))
        )
        chunk_map = {
            row[0].id: (row[0], row[1])
            for row in result.fetchall()
        }
        
        # Build search results
        search_results = []
        for r in results:
            if r.chunk_id in chunk_map:
                chunk, doc = chunk_map[r.chunk_id]
                search_results.append(SearchResultItem(
                    chunk_id=chunk.id,
                    doc_id=doc.id,
                    score=r.score,
                    text=chunk.text,
                    page_number=chunk.page_number,
                    section_heading=chunk.section_heading,
                    is_table=chunk.is_table_chunk,
                    document_filename=doc.filename,
                    document_category=doc.category.value if doc.category else None,
                ))
        
        return search_results
    
    async def keyword_search(
        self,
        query: str,
        org_id: UUID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        db: AsyncSession = None,
    ) -> list[SearchResultItem]:
        """Perform keyword search using PostgreSQL full-text search.
        
        Args:
            query: The search query.
            org_id: Organization ID (for multi-tenancy).
            limit: Maximum number of results.
            doc_ids: Optional filter by document IDs.
            db: Database session.
            
        Returns:
            List of search results ordered by relevance.
        """
        if not db:
            return []
        
        # Build the query with ts_rank
        sql_query = """
            SELECT 
                c.id as chunk_id,
                c.doc_id,
                c.text,
                c.page_number,
                c.section_heading,
                c.is_table_chunk,
                d.filename,
                d.category,
                ts_rank(to_tsvector('english', c.text), plainto_tsquery('english', :query)) as score
            FROM document_chunks c
            JOIN documents d ON c.doc_id = d.id
            WHERE c.org_id = :org_id
              AND d.deleted_at IS NULL
              AND to_tsvector('english', c.text) @@ plainto_tsquery('english', :query)
        """
        
        params = {"query": query, "org_id": str(org_id)}
        
        if doc_ids:
            sql_query += " AND c.doc_id = ANY(:doc_ids)"
            params["doc_ids"] = [str(d) for d in doc_ids]
        
        sql_query += " ORDER BY score DESC LIMIT :limit"
        params["limit"] = limit
        
        result = await db.execute(text(sql_query), params)
        rows = result.fetchall()
        
        return [
            SearchResultItem(
                chunk_id=UUID(str(row.chunk_id)),
                doc_id=UUID(str(row.doc_id)),
                score=float(row.score),
                text=row.text,
                page_number=row.page_number,
                section_heading=row.section_heading,
                is_table=row.is_table_chunk,
                document_filename=row.filename,
                document_category=row.category,
            )
            for row in rows
        ]
    
    async def hybrid_search(
        self,
        query: str,
        org_id: UUID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        db: AsyncSession = None,
        semantic_weight: float = 0.7,
    ) -> list[SearchResultItem]:
        """Perform hybrid search combining semantic and keyword search.
        
        Uses Reciprocal Rank Fusion (RRF) to combine results.
        
        Args:
            query: The search query.
            org_id: Organization ID (for multi-tenancy).
            limit: Maximum number of results.
            doc_ids: Optional filter by document IDs.
            db: Database session.
            semantic_weight: Weight for semantic results (0-1).
            
        Returns:
            List of search results ordered by combined relevance.
        """
        # Get results from both search methods
        semantic_results = await self.semantic_search(
            query, org_id, limit=50, doc_ids=doc_ids, db=db
        )
        keyword_results = await self.keyword_search(
            query, org_id, limit=50, doc_ids=doc_ids, db=db
        )
        
        # RRF constant
        k = 60
        
        # Calculate RRF scores
        rrf_scores: dict[UUID, float] = {}
        chunk_map: dict[UUID, SearchResultItem] = {}
        
        for rank, result in enumerate(semantic_results, 1):
            rrf_scores[result.chunk_id] = (
                rrf_scores.get(result.chunk_id, 0) + 
                semantic_weight / (k + rank)
            )
            chunk_map[result.chunk_id] = result
        
        keyword_weight = 1 - semantic_weight
        for rank, result in enumerate(keyword_results, 1):
            rrf_scores[result.chunk_id] = (
                rrf_scores.get(result.chunk_id, 0) + 
                keyword_weight / (k + rank)
            )
            if result.chunk_id not in chunk_map:
                chunk_map[result.chunk_id] = result
        
        # Sort by RRF score
        sorted_chunks = sorted(
            rrf_scores.items(),
            key=lambda x: x[1],
            reverse=True,
        )[:limit]
        
        # Build final results with updated scores
        results = []
        for chunk_id, rrf_score in sorted_chunks:
            result = chunk_map[chunk_id]
            results.append(SearchResultItem(
                chunk_id=result.chunk_id,
                doc_id=result.doc_id,
                score=rrf_score,
                text=result.text,
                page_number=result.page_number,
                section_heading=result.section_heading,
                is_table=result.is_table,
                document_filename=result.document_filename,
                document_category=result.document_category,
            ))
        
        return results
    
    async def search(
        self,
        query: str,
        org_id: UUID,
        mode: SearchMode = SearchMode.HYBRID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        db: AsyncSession = None,
    ) -> list[SearchResultItem]:
        """Unified search interface.
        
        Args:
            query: The search query.
            org_id: Organization ID (for multi-tenancy).
            mode: Search mode (semantic, keyword, or hybrid).
            limit: Maximum number of results.
            doc_ids: Optional filter by document IDs.
            db: Database session.
            
        Returns:
            List of search results.
        """
        if mode == SearchMode.SEMANTIC:
            return await self.semantic_search(query, org_id, limit, doc_ids, db)
        elif mode == SearchMode.KEYWORD:
            return await self.keyword_search(query, org_id, limit, doc_ids, db)
        else:  # HYBRID
            return await self.hybrid_search(query, org_id, limit, doc_ids, db)


# Singleton instance
search_service = SearchService()
