"""Search service for semantic, keyword, and hybrid search."""

from dataclasses import dataclass, replace
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.degradation import warn_degraded
from app.core.resilience import is_transient
from app.core.tracing import async_span
from app.models.document import DocCategory, Document, DocumentChunk
from app.models.logs import SearchMode
from app.services.embeddings import embeddings_service
from app.services.monitoring import monitoring_service
from app.services.qdrant import PayloadFilterParams, qdrant_service
from app.services.rerank import get_reranker
from app.services.rrf import reciprocal_rank_fusion
from app.services.search_filters import SearchFilterParams
from app.services.semantic_cache import lookup_semantic_cache, store_semantic_cache
from app.services.text import content_tokens

# (chunk id, score, semantic score, keyword score)
ChunkScore = tuple[UUID, float, float | None, float | None]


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
    semantic_score: float | None = None
    keyword_score: float | None = None


class SearchService:
    """Service for document search operations."""

    def _payload_filters(self, filters: SearchFilterParams | None) -> PayloadFilterParams | None:
        if filters is None:
            return None
        return PayloadFilterParams(
            doc_ids=filters.doc_ids,
            categories=filters.categories,
            uploaded_by_user_ids=filters.uploaded_by_user_ids,
            tags=filters.tags,
            mime_types=filters.mime_types,
            created_after=filters.date_range_start,
            created_before=filters.date_range_end,
        )

    async def _hydrate_chunks(
        self,
        db: AsyncSession,
        org_id: UUID,
        chunk_scores: list[ChunkScore],
    ) -> list[SearchResultItem]:
        if not chunk_scores:
            return []
        chunk_ids = [cid for cid, _, _, _ in chunk_scores]
        result = await db.execute(
            select(DocumentChunk, Document)
            .join(Document, DocumentChunk.doc_id == Document.id)
            .where(DocumentChunk.id.in_(chunk_ids))
            .where(DocumentChunk.org_id == org_id)
            .where(Document.deleted_at.is_(None))
        )
        chunk_map = {row[0].id: (row[0], row[1]) for row in result.fetchall()}

        items: list[SearchResultItem] = []
        for chunk_id, score, sem, kw in chunk_scores:
            if chunk_id not in chunk_map:
                continue
            chunk, doc = chunk_map[chunk_id]
            category = doc.category.value if doc.category else None
            items.append(
                SearchResultItem(
                    chunk_id=chunk.id,
                    doc_id=doc.id,
                    score=score,
                    text=chunk.text,
                    page_number=chunk.page_number,
                    section_heading=chunk.section_heading,
                    is_table=chunk.is_table_chunk,
                    document_filename=doc.filename,
                    document_category=category,
                    semantic_score=sem,
                    keyword_score=kw,
                )
            )
        return items

    async def semantic_search(
        self,
        query: str,
        org_id: UUID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        db: AsyncSession | None = None,
        filters: SearchFilterParams | None = None,
    ) -> list[SearchResultItem]:
        async with async_span("rag.embed", org_id=str(org_id)):
            query_embedding = await embeddings_service.embed_text(query)
        payload_filter = self._payload_filters(filters)
        effective_doc_ids = doc_ids or (filters.doc_ids if filters else None)

        # The cache is keyed by org and query only, so a filtered search must bypass it
        cacheable = not effective_doc_ids and not (filters and filters.is_active())
        cached_hits = await lookup_semantic_cache(org_id, query_embedding) if cacheable else None
        if cached_hits and db:
            monitoring_service.record_semantic_cache_hit()
            chunk_scores: list[ChunkScore] = [
                (
                    UUID(row["chunk_id"]),
                    float(row["score"]),
                    float(row.get("semantic_score", row["score"])),
                    None,
                )
                for row in cached_hits
            ]
            return await self._hydrate_chunks(db, org_id, chunk_scores[:limit])

        async with async_span("rag.retrieve", org_id=str(org_id)):
            results = await qdrant_service.search(
                query_vector=query_embedding,
                org_id=org_id,
                limit=limit,
                doc_ids=effective_doc_ids,
                score_threshold=settings.search_semantic_score_threshold,
                payload_filter=payload_filter,
            )

        if not results or not db:
            return []

        if cacheable:
            await store_semantic_cache(
                org_id,
                query,
                query_embedding,
                [
                    {
                        "chunk_id": str(r.chunk_id),
                        "score": r.score,
                        "semantic_score": r.score,
                    }
                    for r in results
                ],
            )

        chunk_scores = [(r.chunk_id, r.score, r.score, None) for r in results]
        return await self._hydrate_chunks(db, org_id, chunk_scores)

    async def keyword_search(
        self,
        query: str,
        org_id: UUID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        db: AsyncSession | None = None,
        filters: SearchFilterParams | None = None,
    ) -> list[SearchResultItem]:
        if not db:
            return []

        dialect = db.bind.dialect.name if db.bind else "postgresql"
        if dialect == "sqlite":
            return await self._keyword_search_sqlite(query, org_id, limit, doc_ids, db, filters)
        return await self._keyword_search_postgres(query, org_id, limit, doc_ids, db, filters)

    def _filter_clauses(
        self,
        filters: SearchFilterParams | None,
        params: dict,
        *,
        table_prefix: str = "d",
    ) -> str:
        clauses = []
        if filters and filters.categories:
            clauses.append(f" AND {table_prefix}.category::text = ANY(:categories)")
            # The enum column stores member names ("REPORT"), not values ("report")
            params["categories"] = [DocCategory(c).name for c in filters.categories]
        if filters and filters.uploaded_by_user_ids:
            clauses.append(f" AND {table_prefix}.uploaded_by_user_id = ANY(:uploaded_by)")
            params["uploaded_by"] = [str(u) for u in filters.uploaded_by_user_ids]
        if filters and filters.mime_types:
            clauses.append(f" AND {table_prefix}.mime_type = ANY(:mime_types)")
            params["mime_types"] = filters.mime_types
        if filters and filters.date_range_start:
            clauses.append(f" AND {table_prefix}.created_at >= :date_start")
            params["date_start"] = filters.date_range_start
        if filters and filters.date_range_end:
            clauses.append(f" AND {table_prefix}.created_at <= :date_end")
            params["date_end"] = filters.date_range_end
        if filters and filters.tags:
            clauses.append(" AND COALESCE(d.doc_metadata::jsonb->'tags', '[]'::jsonb) ?| :tags")
            params["tags"] = filters.tags
        return "".join(clauses)

    async def _keyword_search_postgres(
        self,
        query: str,
        org_id: UUID,
        limit: int,
        doc_ids: list[UUID] | None,
        db: AsyncSession,
        filters: SearchFilterParams | None,
    ) -> list[SearchResultItem]:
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
        params: dict = {"query": query, "org_id": str(org_id), "limit": limit}
        effective_doc_ids = doc_ids or (filters.doc_ids if filters else None)
        if effective_doc_ids:
            sql_query += " AND c.doc_id = ANY(:doc_ids)"
            params["doc_ids"] = [str(d) for d in effective_doc_ids]
        sql_query += self._filter_clauses(filters, params)
        sql_query += " ORDER BY score DESC LIMIT :limit"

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
                document_category=DocCategory[row.category].value if row.category else None,
                semantic_score=None,
                keyword_score=float(row.score),
            )
            for row in rows
        ]

    async def _keyword_search_sqlite(
        self,
        query: str,
        org_id: UUID,
        limit: int,
        doc_ids: list[UUID] | None,
        db: AsyncSession,
        filters: SearchFilterParams | None,
    ) -> list[SearchResultItem]:
        """Token overlap fallback when Postgres FTS is unavailable (tests/eval)."""
        tokens = content_tokens(query)
        if not tokens:
            return []

        stmt = (
            select(DocumentChunk, Document)
            .join(Document, DocumentChunk.doc_id == Document.id)
            .where(DocumentChunk.org_id == org_id)
            .where(Document.deleted_at.is_(None))
        )
        effective_doc_ids = doc_ids or (filters.doc_ids if filters else None)
        if effective_doc_ids:
            stmt = stmt.where(DocumentChunk.doc_id.in_(effective_doc_ids))
        if filters and filters.categories:
            stmt = stmt.where(Document.category.in_(filters.categories))
        if filters and filters.uploaded_by_user_ids:
            stmt = stmt.where(Document.uploaded_by_user_id.in_(filters.uploaded_by_user_ids))
        if filters and filters.mime_types:
            stmt = stmt.where(Document.mime_type.in_(filters.mime_types))
        if filters and filters.date_range_start:
            stmt = stmt.where(Document.created_at >= filters.date_range_start)
        if filters and filters.date_range_end:
            stmt = stmt.where(Document.created_at <= filters.date_range_end)

        result = await db.execute(stmt)
        scored: list[tuple[float, DocumentChunk, Document]] = []
        for chunk, doc in result.fetchall():
            if filters and filters.tags:
                doc_tags = (doc.doc_metadata or {}).get("tags") or []
                if not any(t in doc_tags for t in filters.tags):
                    continue
            chunk_tokens = set(content_tokens(chunk.text))
            score = float(sum(1 for t in tokens if t in chunk_tokens))
            if score > 0:
                scored.append((score, chunk, doc))
        scored.sort(key=lambda x: x[0], reverse=True)

        return [
            SearchResultItem(
                chunk_id=chunk.id,
                doc_id=doc.id,
                score=score,
                text=chunk.text,
                page_number=chunk.page_number,
                section_heading=chunk.section_heading,
                is_table=chunk.is_table_chunk,
                document_filename=doc.filename,
                document_category=doc.category.value if doc.category else None,
                semantic_score=None,
                keyword_score=score,
            )
            for score, chunk, doc in scored[:limit]
        ]

    async def hybrid_search(
        self,
        query: str,
        org_id: UUID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        db: AsyncSession | None = None,
        filters: SearchFilterParams | None = None,
        *,
        retrieve_limit: int | None = None,
        rerank: bool = True,
    ) -> list[SearchResultItem]:
        """Hybrid search: dense + keyword with RRF fusion and optional reranking."""
        pool = retrieve_limit or settings.search_retrieve_limit

        try:
            semantic_results = await self.semantic_search(
                query, org_id, limit=pool, doc_ids=doc_ids, db=db, filters=filters
            )
        except Exception as exc:
            if not is_transient(exc):
                raise
            # Embedding API or Qdrant unreachable: keyword search alone still works
            warn_degraded(
                "vector_search", "unavailable_keyword_only", error_type=type(exc).__name__
            )
            semantic_results = []
        keyword_results = await self.keyword_search(
            query, org_id, limit=pool, doc_ids=doc_ids, db=db, filters=filters
        )

        fused = reciprocal_rank_fusion(
            [semantic_results, keyword_results],
            key_fn=lambda r: r.chunk_id,
            k=settings.search_rrf_k,
            limit=pool,
        )

        sem_map = {r.chunk_id: r for r in semantic_results}
        kw_map = {r.chunk_id: r for r in keyword_results}

        results = []
        for item, rrf_score in fused:
            sem = sem_map.get(item.chunk_id)
            kw = kw_map.get(item.chunk_id)
            results.append(
                replace(
                    item,
                    score=rrf_score,
                    semantic_score=(sem.semantic_score if sem else item.semantic_score),
                    keyword_score=kw.keyword_score if kw else item.keyword_score,
                )
            )

        if rerank and settings.search_reranker != "none":
            async with async_span("rag.rerank", org_id=str(org_id)):
                reranker = get_reranker()
                output_k = min(limit, settings.search_rerank_output_k)
                try:
                    results = await reranker.rerank(query, results, top_k=output_k)
                except Exception as exc:
                    warn_degraded(
                        "reranker",
                        "rerank_failed_using_vector_order",
                        error_type=type(exc).__name__,
                    )
                    results = self._scale_rrf(results[:limit])
        else:
            results = self._scale_rrf(results[:limit])

        return results

    @staticmethod
    def _scale_rrf(results: list[SearchResultItem]) -> list[SearchResultItem]:
        """Scale raw RRF scores (at most 2/(k+1), about 0.03) to 0-1.

        Without a reranker the raw score can never reach `rag_min_relevance_score`, and
        every RAG question would be refused.
        """
        best = 2 / (settings.search_rrf_k + 1)
        return [replace(r, score=r.score / best) for r in results]

    async def search(
        self,
        query: str,
        org_id: UUID,
        mode: SearchMode = SearchMode.HYBRID,
        limit: int = 10,
        doc_ids: list[UUID] | None = None,
        db: AsyncSession | None = None,
        filters: SearchFilterParams | None = None,
    ) -> list[SearchResultItem]:
        if mode == SearchMode.SEMANTIC:
            results = await self.semantic_search(query, org_id, limit, doc_ids, db, filters)
        elif mode == SearchMode.KEYWORD:
            results = await self.keyword_search(query, org_id, limit, doc_ids, db, filters)
        else:
            results = await self.hybrid_search(query, org_id, limit, doc_ids, db, filters)
        return results


search_service = SearchService()
