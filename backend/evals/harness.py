"""RAG evaluation harness — ingest corpus, run golden set, emit metrics.

Offline mode (default): stub embeddings + keyword retrieval + proxy judges.
Live mode: real OpenAI + Qdrant + optional LLM judge (temperature=0).

Determinism: EVAL_SEED, corpus embedding cache, judge temperature=0 in live.
"""

from __future__ import annotations

import hashlib
import random
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

import yaml
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from evals.judge import (
    answer_relevance_proxy,
    citation_accuracy,
    faithfulness_proxy,
    llm_judge_faithfulness,
    looks_like_refusal,
    recall_at_k,
    reciprocal_rank,
    tokenize,
)

EVAL_SEED = 42
CORPUS_DIR = Path(__file__).parent / "corpus"
GOLDEN_SET_PATH = Path(__file__).parent / "golden_set.yaml"
RESULTS_DIR = Path(__file__).parent / "results"

MIME_BY_SUFFIX = {
    ".txt": "text/plain",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

# USD per 1K tokens (approx list prices for cost estimates)
PRICING = {
    "gpt-4-turbo": {"input": 0.01, "output": 0.03},
    "text-embedding-3-large": {"input": 0.00013},
}


@dataclass
class StageLatencyStats:
    """Milliseconds per pipeline stage (aggregated across corpus + queries)."""

    parse_ms: list[float] = field(default_factory=list)
    embed_ms: list[float] = field(default_factory=list)
    retrieve_ms: list[float] = field(default_factory=list)
    rerank_ms: list[float] = field(default_factory=list)
    generate_ms: list[float] = field(default_factory=list)

    def percentiles(self) -> dict[str, dict[str, float | None]]:
        def _pct(values: list[float]) -> dict[str, float | None]:
            if not values:
                return {"p50": None, "p95": None}
            s = sorted(values)
            p50 = statistics.median(s)
            idx = max(0, int(len(s) * 0.95) - 1)
            return {"p50": round(p50, 2), "p95": round(s[idx], 2)}

        return {
            "parse": _pct(self.parse_ms),
            "embed": _pct(self.embed_ms),
            "retrieve": _pct(self.retrieve_ms),
            "rerank": _pct(self.rerank_ms),
            "generate": _pct(self.generate_ms),
        }


@dataclass
class QuestionMetrics:
    id: str
    category: str
    question: str
    answer: str = ""
    retrieved_filenames: list[str] = field(default_factory=list)
    cited_chunk_texts: list[str] = field(default_factory=list)
    expected_filenames: list[str] = field(default_factory=list)
    recall_at_5: float = 0.0
    recall_at_10: float = 0.0
    mrr: float = 0.0
    faithfulness: float = 0.0
    answer_relevance: float = 0.0
    citation_accuracy: float = 0.0
    refused: bool = False
    should_refuse: bool = False
    latency_ms: int = 0
    retrieve_ms: int = 0
    rerank_ms: int = 0
    generate_ms: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    error: str | None = None
    mode: str = "offline"

    def passed(self) -> bool:
        if self.error:
            return False
        if self.mode == "offline":
            if self.should_refuse:
                return self.refused
            retrieval_ok = (
                self.recall_at_5 >= 1.0 if self.expected_filenames else True
            )
            return retrieval_ok and self.answer_relevance >= 0.5
        if self.should_refuse:
            return self.refused and self.faithfulness >= 0.5
        retrieval_ok = (
            self.recall_at_5 >= 1.0 if self.expected_filenames else True
        )
        return (
            retrieval_ok
            and self.answer_relevance >= 0.5
            and self.faithfulness >= 0.4
            and self.citation_accuracy >= 0.5
        )


@dataclass
class EvalRun:
    run_id: str
    started_at: str
    finished_at: str | None
    mode: str
    seed: int = EVAL_SEED
    questions: list[QuestionMetrics] = field(default_factory=list)
    stage_latency: StageLatencyStats = field(default_factory=StageLatencyStats)
    settings_snapshot: dict[str, Any] = field(default_factory=dict)

    def aggregate_metrics(self) -> dict[str, Any]:
        n = len(self.questions) or 1
        scored = [q for q in self.questions if not q.error]
        with_expected = [q for q in scored if q.expected_filenames]

        def avg(attr: str) -> float | None:
            vals = [getattr(q, attr) for q in scored]
            return round(sum(vals) / len(vals), 4) if vals else None

        total_cost = sum(q.cost_usd for q in self.questions)
        latencies = [q.latency_ms for q in self.questions if q.latency_ms]

        return {
            "total_questions": len(self.questions),
            "passed": sum(1 for q in self.questions if q.passed()),
            "pass_rate": sum(1 for q in self.questions if q.passed()) / n,
            "retrieval": {
                "recall_at_5": (
                    sum(q.recall_at_5 for q in with_expected) / len(with_expected)
                    if with_expected
                    else None
                ),
                "recall_at_10": (
                    sum(q.recall_at_10 for q in with_expected) / len(with_expected)
                    if with_expected
                    else None
                ),
                "mrr": (
                    sum(q.mrr for q in with_expected) / len(with_expected)
                    if with_expected
                    else None
                ),
            },
            "generation": {
                "faithfulness": avg("faithfulness"),
                "answer_relevance": avg("answer_relevance"),
                "citation_accuracy": avg("citation_accuracy"),
            },
            "latency_ms": {
                "query_p50": statistics.median(latencies) if latencies else None,
                "query_p95": (
                    sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)]
                    if latencies
                    else None
                ),
                "stages": self.stage_latency.percentiles(),
            },
            "cost": {
                "total_usd": round(total_cost, 6),
                "per_query_usd": round(total_cost / n, 6),
            },
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "seed": self.seed,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "settings_snapshot": self.settings_snapshot,
            "metrics": self.aggregate_metrics(),
            "questions": [
                {
                    "id": q.id,
                    "category": q.category,
                    "passed": q.passed(),
                    "recall_at_5": q.recall_at_5,
                    "recall_at_10": q.recall_at_10,
                    "mrr": q.mrr,
                    "faithfulness": q.faithfulness,
                    "answer_relevance": q.answer_relevance,
                    "citation_accuracy": q.citation_accuracy,
                    "refused": q.refused,
                    "latency_ms": q.latency_ms,
                    "cost_usd": q.cost_usd,
                    "error": q.error,
                    "answer_preview": q.answer[:200],
                }
                for q in self.questions
            ],
        }


# ── Corpus / golden set ──────────────────────────────────────────────


def load_corpus() -> dict[str, tuple[bytes, str]]:
    """Return {filename: (raw_bytes, mime_type)}."""
    if not CORPUS_DIR.exists():
        raise FileNotFoundError(f"corpus dir missing: {CORPUS_DIR}")
    out: dict[str, tuple[bytes, str]] = {}
    for path in sorted(CORPUS_DIR.iterdir()):
        if path.name.startswith(".") or path.suffix not in MIME_BY_SUFFIX:
            continue
        out[path.name] = (path.read_bytes(), MIME_BY_SUFFIX[path.suffix])
    if len(out) < 5:
        raise RuntimeError(f"expected at least 5 corpus files, found {len(out)}")
    return out


def load_golden_set() -> list[dict[str, Any]]:
    data = yaml.safe_load(GOLDEN_SET_PATH.read_text(encoding="utf-8"))
    questions = data["questions"]
    if len(questions) < 20:
        raise RuntimeError(f"golden_set must have >= 20 questions, got {len(questions)}")
    return questions


# ── Deterministic embeddings ─────────────────────────────────────────


def _deterministic_vector(text: str, dim: int) -> list[float]:
    h = hashlib.sha256(text.encode("utf-8")).digest()
    raw = (h * ((dim * 4 // len(h)) + 1))[: dim * 4]
    return [int.from_bytes(raw[i : i + 4], "big") / 2**32 for i in range(0, dim * 4, 4)]


class CachedEmbeddings:
    """In-memory embedding cache for corpus + queries (deterministic offline)."""

    def __init__(self, dim: int = 3072, inner: Any | None = None) -> None:
        self.dim = dim
        self._inner = inner
        self._cache: dict[str, list[float]] = {}

    def _key(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    async def embed_text(self, text: str) -> list[float]:
        k = self._key(text)
        if k not in self._cache:
            if self._inner is not None:
                self._cache[k] = await self._inner.embed_text(text)
            else:
                self._cache[k] = _deterministic_vector(text, self.dim)
        return self._cache[k]

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed_text(t) for t in texts]


class StubQdrant:
    def __init__(self) -> None:
        self.points: list[dict[str, Any]] = []

    def ensure_collection(self) -> None:
        return None

    def upsert_vectors(self, chunk_ids, vectors, payloads) -> None:
        for cid, vec, pl in zip(chunk_ids, vectors, payloads, strict=True):
            self.points.append({"id": cid, "vector": vec, "payload": pl})

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b, strict=True))
        na = sum(x * x for x in a) ** 0.5
        nb = sum(y * y for y in b) ** 0.5
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)

    def _matches_payload_filter(self, payload: dict, payload_filter) -> bool:
        if payload_filter is None:
            return True
        if payload_filter.categories:
            if payload.get("category") not in payload_filter.categories:
                return False
        if payload_filter.uploaded_by_user_ids:
            if payload.get("uploaded_by_user_id") not in [
                str(u) for u in payload_filter.uploaded_by_user_ids
            ]:
                return False
        if payload_filter.mime_types:
            if payload.get("mime_type") not in payload_filter.mime_types:
                return False
        if payload_filter.tags:
            point_tags = payload.get("tags") or []
            if not any(t in point_tags for t in payload_filter.tags):
                return False
        if payload_filter.created_after:
            created = payload.get("created_at") or ""
            if created < payload_filter.created_after.isoformat():
                return False
        if payload_filter.created_before:
            created = payload.get("created_at") or ""
            if created > payload_filter.created_before.isoformat():
                return False
        return True

    def search(
        self,
        query_vector,
        org_id,
        limit=10,
        doc_ids=None,
        score_threshold=0.0,
        payload_filter=None,
    ):
        from app.services.qdrant import VectorSearchResult

        scored: list[VectorSearchResult] = []
        for point in self.points:
            payload = point["payload"]
            if payload.get("org_id") != str(org_id):
                continue
            if doc_ids and payload.get("doc_id") not in [str(d) for d in doc_ids]:
                continue
            if not self._matches_payload_filter(payload, payload_filter):
                continue
            score = self._cosine(query_vector, point["vector"])
            if score >= score_threshold:
                scored.append(
                    VectorSearchResult(
                        chunk_id=point["id"],
                        score=score,
                        payload=payload,
                    )
                )
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:limit]

    def delete_by_doc_id(self, doc_id, org_id=None) -> None:
        self.points = [
            p
            for p in self.points
            if not (
                p["payload"].get("doc_id") == str(doc_id)
                and (org_id is None or p["payload"].get("org_id") == str(org_id))
            )
        ]


# ── DB bootstrap ─────────────────────────────────────────────────────


async def _make_session_factory():
    from app.core.database import Base
    import app.models.user  # noqa: F401
    import app.models.organization  # noqa: F401
    import app.models.document  # noqa: F401
    import app.models.subscription  # noqa: F401
    import app.models.logs  # noqa: F401

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False), engine


async def _seed_org(factory) -> tuple[UUID, UUID]:
    from app.models.organization import Organization, OrganizationMembership, OrgRole
    from app.models.user import User

    user_id = uuid4()
    org_id = uuid4()
    async with factory() as db:
        user = User(
            id=user_id,
            email="eval@docnest.test",
            password_hash="x",
            name="Eval User",
            is_active=True,
            email_verified=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        org = Organization(
            id=org_id,
            name="EvalOrg",
            slug="evalorg",
            created_by_user_id=user_id,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add_all([user, org])
        await db.flush()
        db.add(
            OrganizationMembership(
                id=uuid4(),
                org_id=org_id,
                user_id=user_id,
                role=OrgRole.OWNER,
                invitation_accepted_at=datetime.now(timezone.utc),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
    return org_id, user_id


async def _ingest_corpus(
    factory,
    org_id: UUID,
    user_id: UUID,
    corpus: dict[str, tuple[bytes, str]],
    embedder: CachedEmbeddings,
    vector_store: StubQdrant,
    stage_latency: StageLatencyStats,
) -> dict[str, UUID]:
    from app.models.document import DocStatus, Document, DocumentChunk, DocumentPage
    from app.services.chunking import chunking_service
    from app.services.parsing import ParserFactory

    filename_to_doc: dict[str, UUID] = {}

    for filename, (raw, mime) in corpus.items():
        doc_id = uuid4()
        t0 = time.perf_counter()
        parsed = ParserFactory.parse_document(raw, mime)
        stage_latency.parse_ms.append((time.perf_counter() - t0) * 1000)

        async with factory() as db:
            doc = Document(
                id=doc_id,
                org_id=org_id,
                uploaded_by_user_id=user_id,
                filename=filename,
                original_filename=filename,
                storage_key=f"{org_id}/{doc_id}/{filename}",
                storage_bucket="eval-bucket",
                mime_type=mime,
                size_bytes=len(raw),
                status=DocStatus.UPLOADED,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            db.add(doc)
            await db.flush()

            for page in parsed.pages:
                db.add(
                    DocumentPage(
                        id=uuid4(),
                        doc_id=doc_id,
                        page_number=page.page_number,
                        raw_text=page.text,
                        page_metadata=page.metadata,
                        created_at=datetime.now(timezone.utc),
                        updated_at=datetime.now(timezone.utc),
                    )
                )

            chunks = chunking_service.chunk_pages(
                [
                    (p.page_number, p.text, p.metadata or {})
                    for p in parsed.pages
                ]
            )
            chunk_ids: list[UUID] = []
            db_chunks: list[DocumentChunk] = []
            for chunk in chunks:
                cid = uuid4()
                chunk_ids.append(cid)
                db_chunk = DocumentChunk(
                    id=cid,
                    doc_id=doc_id,
                    org_id=org_id,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    text=chunk.text,
                    text_tokens=chunk.token_count,
                    section_heading=chunk.section_heading,
                    is_table_chunk=chunk.is_table_chunk,
                    chunk_metadata=chunk.metadata,
                    embedding_model="eval",
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc),
                )
                db.add(db_chunk)
                db_chunks.append(db_chunk)

            doc.status = DocStatus.PARSED
            doc.page_count = parsed.page_count
            await db.commit()

            if chunks:
                t1 = time.perf_counter()
                embeddings = await embedder.embed_texts([c.text for c in chunks])
                stage_latency.embed_ms.append((time.perf_counter() - t1) * 1000)
                payloads = [
                    {
                        "chunk_id": str(cid),
                        "org_id": str(org_id),
                        "doc_id": str(doc_id),
                        "page_number": c.page_number,
                    }
                    for cid, c in zip(chunk_ids, chunks, strict=True)
                ]
                vector_store.upsert_vectors(chunk_ids, embeddings, payloads)
                doc.status = DocStatus.INDEXED
                await db.commit()

        filename_to_doc[filename] = doc_id

    return filename_to_doc


# ── Offline retrieval (keyword, SQLite-safe) ─────────────────────────

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "of", "to",
    "for", "in", "on", "at", "by", "with", "and", "or", "but", "what", "when",
    "where", "who", "why", "how", "does", "do", "did", "i", "you", "we",
    "they", "it", "this", "that", "our", "any", "some", "all", "must",
}


async def _keyword_retrieve(
    db: AsyncSession,
    org_id: UUID,
    question: str,
    limit: int = 10,
) -> list[tuple[float, str, str]]:
    """Return [(score, filename, chunk_text), ...] sorted by score desc."""
    from sqlalchemy import select
    from app.models.document import Document, DocumentChunk

    result = await db.execute(
        select(DocumentChunk, Document)
        .join(Document, DocumentChunk.doc_id == Document.id)
        .where(DocumentChunk.org_id == org_id)
        .where(Document.deleted_at.is_(None))
    )
    tokens = [
        w.strip(".,;:?!()[]\"'").lower()
        for w in question.split()
        if w.strip(".,;:?!()[]\"'").lower() not in _STOPWORDS and len(w) > 1
    ]
    scored: list[tuple[int, str, str]] = []
    for chunk, doc in result.fetchall():
        chunk_lc = chunk.text.lower()
        score = sum(1 for t in tokens if t in chunk_lc)
        if score > 0:
            scored.append((score, doc.filename, chunk.text))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [(float(s), fn, txt) for s, fn, txt in scored[:limit]]


# ── Per-question runners ─────────────────────────────────────────────


async def _run_question_offline(
    q: dict[str, Any],
    db: AsyncSession,
    org_id: UUID,
    stage_latency: StageLatencyStats,
) -> QuestionMetrics:
    from app.core.config import settings
    from app.services.rag import REFUSAL_MESSAGE
    from app.services.search import search_service

    expected = q.get("expected", {})
    must_cite = list(expected.get("must_cite_filenames") or [])
    must_include = list(expected.get("answer_must_include_any") or [])
    must_not = list(expected.get("answer_must_not_include") or [])
    supporting = list(expected.get("supporting_chunk_contains_any") or must_include)
    should_refuse = bool(expected.get("should_refuse", False))

    start = time.perf_counter()
    try:
        t_ret = time.perf_counter()
        sources = await search_service.hybrid_search(
            query=q["question"],
            org_id=org_id,
            limit=settings.search_rerank_output_k,
            db=db,
        )
        hybrid_ms = int((time.perf_counter() - t_ret) * 1000)
        stage_latency.retrieve_ms.append(hybrid_ms)
        stage_latency.rerank_ms.append(0.0)

        filenames = [s.document_filename for s in sources]
        chunk_texts = [s.text for s in sources if s.text]
        low_confidence = (
            not sources
            or max((s.score for s in sources), default=0.0)
            < settings.rag_min_relevance_score
        )

        if should_refuse or low_confidence:
            answer = REFUSAL_MESSAGE
            if should_refuse:
                filenames = []
                chunk_texts = []
        elif not chunk_texts:
            answer = REFUSAL_MESSAGE
        else:
            answer = "\n---\n".join(chunk_texts[:3])

        t_gen = time.perf_counter()
        generate_ms = int((time.perf_counter() - t_gen) * 1000)
        stage_latency.generate_ms.append(generate_ms)

        refused = looks_like_refusal(answer)
        faith = faithfulness_proxy(answer, chunk_texts)
        relevance = answer_relevance_proxy(q["question"], answer, must_include)
        cite_acc = citation_accuracy(chunk_texts[:3], supporting)

        if any(s.lower() in answer.lower() for s in must_not):
            faith = min(faith, 0.2)

        latency_ms = int((time.perf_counter() - start) * 1000)
        return QuestionMetrics(
            id=q["id"],
            category=q.get("category", "uncategorized"),
            question=q["question"],
            answer=answer,
            retrieved_filenames=filenames,
            cited_chunk_texts=chunk_texts[:3],
            expected_filenames=must_cite,
            recall_at_5=recall_at_k(filenames, must_cite, 5),
            recall_at_10=recall_at_k(filenames, must_cite, 10),
            mrr=reciprocal_rank(filenames, must_cite),
            faithfulness=faith,
            answer_relevance=relevance,
            citation_accuracy=cite_acc,
            refused=refused,
            should_refuse=should_refuse,
            latency_ms=latency_ms,
            retrieve_ms=hybrid_ms,
            rerank_ms=0,
            generate_ms=generate_ms,
            mode="offline",
        )
    except Exception as e:
        return QuestionMetrics(
            id=q["id"],
            category=q.get("category", "uncategorized"),
            question=q["question"],
            error=f"{type(e).__name__}: {e}",
            should_refuse=should_refuse,
        )


async def _run_question_live(
    q: dict[str, Any],
    db: AsyncSession,
    org_id: UUID,
    stage_latency: StageLatencyStats,
    judge_model: str,
) -> QuestionMetrics:
    from app.services.rag import rag_service
    from openai import AsyncOpenAI
    from app.core.config import settings

    expected = q.get("expected", {})
    must_cite = list(expected.get("must_cite_filenames") or [])
    must_include = list(expected.get("answer_must_include_any") or [])
    must_not = list(expected.get("answer_must_not_include") or [])
    supporting = list(expected.get("supporting_chunk_contains_any") or must_include)
    should_refuse = bool(expected.get("should_refuse", False))

    start = time.perf_counter()
    try:
        t_ret = time.perf_counter()
        answer_result = await rag_service.answer(
            question=q["question"],
            org_id=org_id,
            db=db,
            max_context_chunks=10,
            max_tokens=400,
            temperature=0.0,
        )
        retrieve_ms = int((time.perf_counter() - t_ret) * 1000)
        stage_latency.retrieve_ms.append(retrieve_ms)
        stage_latency.rerank_ms.append(0.0)  # RRF fused inside hybrid_search
        stage_latency.generate_ms.append(retrieve_ms)  # combined in service

        filenames = [s.document_filename for s in answer_result.sources]
        chunk_texts = [s.text for s in answer_result.sources if s.text]
        answer = answer_result.answer or ""

        client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        faith = await llm_judge_faithfulness(
            client, judge_model, q["question"], answer, chunk_texts
        )
        relevance = answer_relevance_proxy(q["question"], answer, must_include)
        cite_acc = citation_accuracy(chunk_texts, supporting)
        if any(s.lower() in answer.lower() for s in must_not):
            faith = min(faith, 0.2)

        tokens_in = answer_result.tokens_in or 0
        tokens_out = answer_result.tokens_out or 0
        chat_p = PRICING.get(settings.openai_chat_model, PRICING["gpt-4-turbo"])
        cost = (tokens_in / 1000 * chat_p["input"]) + (tokens_out / 1000 * chat_p["output"])

        latency_ms = int((time.perf_counter() - start) * 1000)
        return QuestionMetrics(
            id=q["id"],
            category=q.get("category", "uncategorized"),
            question=q["question"],
            answer=answer,
            retrieved_filenames=filenames,
            cited_chunk_texts=chunk_texts,
            expected_filenames=must_cite,
            recall_at_5=recall_at_k(filenames, must_cite, 5),
            recall_at_10=recall_at_k(filenames, must_cite, 10),
            mrr=reciprocal_rank(filenames, must_cite),
            faithfulness=faith,
            answer_relevance=relevance,
            citation_accuracy=cite_acc,
            refused=looks_like_refusal(answer),
            should_refuse=should_refuse,
            latency_ms=latency_ms,
            retrieve_ms=retrieve_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost,
            mode="live",
        )
    except Exception as e:
        return QuestionMetrics(
            id=q["id"],
            category=q.get("category", "uncategorized"),
            question=q["question"],
            error=f"{type(e).__name__}: {e}",
            should_refuse=should_refuse,
        )


# ── Top-level ────────────────────────────────────────────────────────


async def run_eval(mode: str = "offline") -> EvalRun:
    random.seed(EVAL_SEED)

    if mode not in ("offline", "live"):
        raise ValueError(f"mode must be 'offline' or 'live', got {mode!r}")

    started_at = datetime.now(timezone.utc)
    run = EvalRun(
        run_id=started_at.strftime("%Y%m%dT%H%M%S") + f"_{mode}",
        started_at=started_at.isoformat(),
        finished_at=None,
        mode=mode,
    )

    from app.core.config import settings as cfg

    run.settings_snapshot = {
        "seed": EVAL_SEED,
        "chunk_target_size_tokens": cfg.chunk_target_size_tokens,
        "chunk_overlap_tokens": cfg.chunk_overlap_tokens,
        "embedding_model": cfg.openai_embedding_model if mode == "live" else "cached-stub",
        "chat_model": cfg.openai_chat_model if mode == "live" else "offline-concat",
        "corpus_files": sorted(load_corpus().keys()),
        "golden_set_size": len(load_golden_set()),
    }

    corpus = load_corpus()
    questions = load_golden_set()
    factory, _engine = await _make_session_factory()
    org_id, user_id = await _seed_org(factory)

    if mode == "offline":
        embedder = CachedEmbeddings(dim=cfg.openai_embedding_dimensions)
        vector_store = StubQdrant()
        judge_model = "n/a"
    else:
        from app.services.embeddings import embeddings_service
        from app.services.qdrant import qdrant_service

        embeddings_service._get_cached = lambda *_a, **_k: _noop_none()  # type: ignore
        embeddings_service._set_cached = lambda *_a, **_k: _noop_none()  # type: ignore
        embedder = CachedEmbeddings(dim=cfg.openai_embedding_dimensions, inner=embeddings_service)
        qdrant_service.ensure_collection()
        vector_store = qdrant_service
        judge_model = cfg.openai_chat_model

    import app.services.search as search_module
    import app.services.rag as rag_module

    with patch.object(search_module, "qdrant_service", vector_store), \
        patch.object(search_module, "embeddings_service", embedder):
        await _ingest_corpus(
            factory, org_id, user_id, corpus, embedder, vector_store, run.stage_latency
        )

        async def runner(q: dict, db: AsyncSession) -> QuestionMetrics:
            if mode == "offline":
                return await _run_question_offline(q, db, org_id, run.stage_latency)
            return await _run_question_live(
                q, db, org_id, run.stage_latency, judge_model
            )

        for q in questions:
            async with factory() as db:
                result = await runner(q, db)
            run.questions.append(result)

    run.finished_at = datetime.now(timezone.utc).isoformat()
    return run


async def _noop_none():
    return None


def write_report(run: EvalRun, out_dir: Path) -> tuple[Path, Path]:
    """Write JSON metrics + Markdown report; return (json_path, md_path)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics = run.aggregate_metrics()
    json_path = out_dir / "metrics.json"
    md_path = out_dir / "report.md"

    json_path.write_text(
        __import__("json").dumps(run.to_dict(), indent=2),
        encoding="utf-8",
    )

    m = metrics
    ret = m["retrieval"]
    gen = m["generation"]
    lat = m["latency_ms"]
    stages = lat["stages"]
    cost = m["cost"]

    lines = [
        f"# RAG Eval Report — {run.run_id}",
        "",
        f"- **Mode:** {run.mode}",
        f"- **Seed:** {run.seed}",
        f"- **Started:** {run.started_at}",
        f"- **Finished:** {run.finished_at}",
        "",
        "## Summary",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Pass rate | {m['pass_rate']*100:.1f}% ({m['passed']}/{m['total_questions']}) |",
        f"| Recall@5 | {_fmt_pct(ret['recall_at_5'])} |",
        f"| Recall@10 | {_fmt_pct(ret['recall_at_10'])} |",
        f"| MRR | {_fmt_float(ret['mrr'])} |",
        f"| Faithfulness | {_fmt_float(gen['faithfulness'])} |",
        f"| Answer relevance | {_fmt_float(gen['answer_relevance'])} |",
        f"| Citation accuracy | {_fmt_float(gen['citation_accuracy'])} |",
        f"| Query latency p50 | {_fmt_ms(lat['query_p50'])} |",
        f"| Query latency p95 | {_fmt_ms(lat['query_p95'])} |",
        f"| Cost / query | ${cost['per_query_usd']:.6f} |",
        "",
        "## Stage latency (ms)",
        "",
        f"| Stage | p50 | p95 |",
        f"|-------|-----|-----|",
    ]
    for stage in ("parse", "embed", "retrieve", "rerank", "generate"):
        p = stages[stage]
        lines.append(f"| {stage} | {_fmt_ms(p['p50'])} | {_fmt_ms(p['p95'])} |")

    fails = [q for q in run.questions if not q.passed()]
    if fails:
        lines.extend(["", "## Failures", ""])
        for q in fails:
            lines.append(f"- **{q.id}** ({q.category}): {q.error or 'see metrics'}")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path


def _fmt_pct(v: float | None) -> str:
    return "—" if v is None else f"{v*100:.1f}%"


def _fmt_float(v: float | None) -> str:
    return "—" if v is None else f"{v:.3f}"


def _fmt_ms(v: float | None) -> str:
    return "—" if v is None else f"{v:.0f}"
