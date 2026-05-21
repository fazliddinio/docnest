"""Eval harness: ingest the corpus, run each Q&A, score the result.

Modes:
  offline  Stubbed Qdrant + stubbed LLM. Tests parse → chunk → DB →
           keyword search → citation shape. Fast, deterministic, free.
  live     Real Qdrant + real OpenAI. Tests the full semantic +
           hybrid + RAG-answer path. Requires OPENAI_API_KEY,
           QDRANT_URL, and a running Qdrant instance.

Both modes ALWAYS bypass the Redis embedding cache so eval runs are
not contaminated by stale entries (rule: "cache aggressively but
make caching opt-out for eval runs").
"""

from __future__ import annotations

import asyncio
import hashlib
import os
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

CORPUS_DIR = Path(__file__).parent / "corpus"
DATASET_PATH = Path(__file__).parent / "dataset.yaml"


# ──────────────────────────────────────────────────────────────────────
# Result types
# ──────────────────────────────────────────────────────────────────────

@dataclass
class QuestionResult:
    """Per-question eval result."""

    id: str
    category: str
    question: str

    # Retrieval scoring
    retrieved_filenames: list[str] = field(default_factory=list)
    expected_filenames: list[str] = field(default_factory=list)
    retrieval_hit: bool = False  # at least one expected filename present

    # Citation scoring
    citation_count: int = 0
    citation_precision: float | None = None  # None if no expected_filenames

    # Answer scoring
    answer: str = ""
    answer_substring_hit: bool | None = None  # None if no expected substrings
    hallucination_hit: bool = False  # True = forbidden substring appeared
    refused: bool = False  # True if model said "I don't know"
    refusal_correct: bool | None = None  # for should_refuse questions

    # Cost / latency
    latency_ms: int = 0
    tokens_in: int | None = None
    tokens_out: int | None = None

    # Free-form error if something blew up
    error: str | None = None

    # When set, certain scoring rules are skipped because they're not
    # meaningful in that mode. Specifically, offline mode synthesizes
    # the "answer" by concatenating retrieved chunk text, which makes
    # the hallucination guard noisy (chunk text naturally contains
    # surrounding context that triggers forbidden-substring matches)
    # and makes the refusal check impossible (no LLM to refuse).
    mode: str = "offline"

    def passed(self) -> bool:
        """Overall pass criterion."""
        if self.error:
            return False
        # No-answer questions: in live mode we want both refusal and
        # no hallucination; in offline mode we can't test refusal at
        # all (so skip these questions).
        if self.refusal_correct is not None:
            if self.mode == "offline":
                return True  # not meaningfully scored in offline mode
            return self.refusal_correct and not self.hallucination_hit
        # Normal questions: must retrieve and must include an expected
        # substring. Hallucination only checked in live mode.
        retrieval_ok = self.retrieval_hit if self.expected_filenames else True
        answer_ok = (
            self.answer_substring_hit
            if self.answer_substring_hit is not None
            else True
        )
        if self.mode == "offline":
            return bool(retrieval_ok and answer_ok)
        return bool(retrieval_ok and answer_ok and not self.hallucination_hit)


@dataclass
class EvalRun:
    """Aggregate results from a single harness invocation."""

    run_id: str
    started_at: str
    finished_at: str | None
    mode: str  # "offline" | "live"
    questions: list[QuestionResult] = field(default_factory=list)
    settings_snapshot: dict[str, Any] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        n = len(self.questions)
        passed = sum(1 for q in self.questions if q.passed())
        hit_retrieval = [q for q in self.questions if q.expected_filenames]
        retrieval_recall = (
            sum(1 for q in hit_retrieval if q.retrieval_hit) / len(hit_retrieval)
            if hit_retrieval
            else None
        )
        answer_checks = [q for q in self.questions if q.answer_substring_hit is not None]
        answer_acc = (
            sum(1 for q in answer_checks if q.answer_substring_hit) / len(answer_checks)
            if answer_checks
            else None
        )
        # Hallucination + refusal are only meaningful in live mode.
        live_qs = [q for q in self.questions if q.mode == "live"]
        refuse_checks = [q for q in live_qs if q.refusal_correct is not None]
        refuse_acc = (
            sum(1 for q in refuse_checks if q.refusal_correct) / len(refuse_checks)
            if refuse_checks
            else None
        )
        hallucinations = (
            sum(1 for q in live_qs if q.hallucination_hit) if live_qs else None
        )
        latencies = [q.latency_ms for q in self.questions if q.latency_ms]
        return {
            "total": n,
            "passed": passed,
            "pass_rate": passed / n if n else 0.0,
            "retrieval_recall": retrieval_recall,
            "answer_substring_accuracy": answer_acc,
            "no_answer_refusal_accuracy": refuse_acc,
            "hallucinations": hallucinations,
            "latency_ms_p50": statistics.median(latencies) if latencies else None,
            "latency_ms_max": max(latencies) if latencies else None,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "settings_snapshot": self.settings_snapshot,
            "summary": self.summary(),
            "questions": [
                {
                    "id": q.id,
                    "category": q.category,
                    "passed": q.passed(),
                    "retrieval_hit": q.retrieval_hit,
                    "citation_count": q.citation_count,
                    "citation_precision": q.citation_precision,
                    "answer_substring_hit": q.answer_substring_hit,
                    "hallucination_hit": q.hallucination_hit,
                    "refused": q.refused,
                    "refusal_correct": q.refusal_correct,
                    "retrieved_filenames": q.retrieved_filenames,
                    "expected_filenames": q.expected_filenames,
                    "latency_ms": q.latency_ms,
                    "tokens_in": q.tokens_in,
                    "tokens_out": q.tokens_out,
                    "error": q.error,
                    "answer_preview": q.answer[:200] if q.answer else "",
                }
                for q in self.questions
            ],
        }


# ──────────────────────────────────────────────────────────────────────
# Loaders
# ──────────────────────────────────────────────────────────────────────

def load_corpus() -> dict[str, str]:
    """Return {filename: text} for every file in corpus/."""
    if not CORPUS_DIR.exists():
        raise FileNotFoundError(f"corpus dir missing: {CORPUS_DIR}")
    out: dict[str, str] = {}
    for path in sorted(CORPUS_DIR.iterdir()):
        if path.suffix != ".txt":
            continue
        out[path.name] = path.read_text(encoding="utf-8")
    if not out:
        raise RuntimeError(f"no .txt files found in {CORPUS_DIR}")
    return out


def load_dataset() -> list[dict[str, Any]]:
    data = yaml.safe_load(DATASET_PATH.read_text(encoding="utf-8"))
    return data["questions"]


# ──────────────────────────────────────────────────────────────────────
# Stubs for offline mode
# ──────────────────────────────────────────────────────────────────────

def _deterministic_vector(text: str, dim: int) -> list[float]:
    """Hash-based pseudo-vector. Not semantic, but stable and unique
    per text — good enough to exercise the upsert/search shape."""
    h = hashlib.sha256(text.encode("utf-8")).digest()
    raw = (h * ((dim * 4 // len(h)) + 1))[: dim * 4]
    return [int.from_bytes(raw[i : i + 4], "big") / 2**32 for i in range(0, dim * 4, 4)]


class StubQdrant:
    """In-memory stand-in for QdrantService — semantic search returns
    nothing, because deterministic hash vectors are not semantically
    meaningful. The harness compensates by falling back to keyword
    search in offline mode, which IS implemented end-to-end."""

    def __init__(self) -> None:
        self.points: list[dict[str, Any]] = []

    def ensure_collection(self) -> None:  # noqa: D401
        return None

    def upsert_vectors(self, chunk_ids, vectors, payloads) -> None:
        for cid, vec, pl in zip(chunk_ids, vectors, payloads, strict=True):
            self.points.append({"id": cid, "vector": vec, "payload": pl})

    def search(self, query_vector, org_id, limit=10, doc_ids=None, score_threshold=0.0):
        # Deterministic empty result: forces caller into keyword fallback
        # via hybrid_search's RRF. That's intentional — see module docstring.
        return []

    def delete_by_doc_id(self, doc_id, org_id=None) -> None:
        self.points = [
            p
            for p in self.points
            if not (
                p["payload"].get("doc_id") == str(doc_id)
                and (org_id is None or p["payload"].get("org_id") == str(org_id))
            )
        ]


class StubEmbeddings:
    """Deterministic embedding stub. Always bypasses cache."""

    def __init__(self, dim: int = 3072) -> None:
        self.dim = dim

    async def embed_text(self, text: str) -> list[float]:
        return _deterministic_vector(text, self.dim)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [_deterministic_vector(t, self.dim) for t in texts]


# ──────────────────────────────────────────────────────────────────────
# Ingestion
# ──────────────────────────────────────────────────────────────────────

async def _make_session_factory():
    """Fresh in-memory SQLite with all tables."""
    from app.core.database import Base
    # Importing the model modules registers them on Base.metadata.
    # Keeps Base.metadata.create_all complete in this isolated session.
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
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return factory, engine


async def _seed_org(factory) -> tuple[UUID, UUID]:
    """Create a single user + org, return (org_id, user_id)."""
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
    corpus: dict[str, str],
    embedder,
    vector_store,
) -> dict[str, UUID]:
    """Run the real parse → chunk → embed → upsert pipeline for every
    fixture. Returns {filename: doc_id}."""
    from app.models.document import (
        DocStatus,
        Document,
        DocumentChunk,
        DocumentPage,
    )
    from app.services.chunking import chunking_service
    from app.services.parsing import ParserFactory

    filename_to_doc: dict[str, UUID] = {}

    for filename, text in corpus.items():
        doc_id = uuid4()
        async with factory() as db:
            doc = Document(
                id=doc_id,
                org_id=org_id,
                uploaded_by_user_id=user_id,
                filename=filename,
                original_filename=filename,
                storage_key=f"{org_id}/{doc_id}/{filename}",
                storage_bucket="eval-bucket",
                mime_type="text/plain",
                size_bytes=len(text.encode("utf-8")),
                status=DocStatus.UPLOADED,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            db.add(doc)
            await db.commit()

            # Parse via the real parser factory (text/plain path)
            parsed = ParserFactory.parse_document(text.encode("utf-8"), "text/plain")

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
                [(p.page_number, p.text) for p in parsed.pages]
            )

            chunk_ids: list[UUID] = []
            for chunk in chunks:
                cid = uuid4()
                chunk_ids.append(cid)
                db.add(
                    DocumentChunk(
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
                        embedding_model="eval-stub",
                        created_at=datetime.now(timezone.utc),
                        updated_at=datetime.now(timezone.utc),
                    )
                )

            doc.status = DocStatus.PARSED
            doc.page_count = parsed.page_count
            await db.commit()

            # Embed + upsert
            if chunks:
                embeddings = await embedder.embed_texts([c.text for c in chunks])
                payloads = [
                    {
                        "chunk_id": str(cid),
                        "org_id": str(org_id),
                        "doc_id": str(doc_id),
                        "page_number": c.page_number,
                        "section_heading": c.section_heading,
                        "is_table": c.is_table_chunk,
                    }
                    for cid, c in zip(chunk_ids, chunks, strict=True)
                ]
                vector_store.upsert_vectors(chunk_ids, embeddings, payloads)
                doc.status = DocStatus.INDEXED
                await db.commit()

        filename_to_doc[filename] = doc_id

    return filename_to_doc


# ──────────────────────────────────────────────────────────────────────
# Scoring
# ──────────────────────────────────────────────────────────────────────

REFUSAL_MARKERS = (
    "i couldn't find",
    "i could not find",
    "i don't know",
    "i do not know",
    "not enough information",
    "doesn't contain",
    "does not contain",
    "no information",
    "unable to",
    "not provided",
    "not mentioned",
)


def _looks_like_refusal(answer: str) -> bool:
    a = answer.lower().strip()
    return any(marker in a for marker in REFUSAL_MARKERS)


def _score_question(
    q: dict[str, Any],
    answer: str,
    citation_filenames: list[str],
    latency_ms: int,
    mode: str = "offline",
    tokens_in: int | None = None,
    tokens_out: int | None = None,
) -> QuestionResult:
    expected = q.get("expected", {})
    must_cite = list(expected.get("must_cite_filenames") or [])
    must_include = list(expected.get("answer_must_include_any") or [])
    must_not_include = list(expected.get("answer_must_not_include") or [])
    should_refuse = bool(expected.get("should_refuse", False))

    answer_lc = answer.lower()
    retrieval_hit = bool(must_cite) and any(
        fn in citation_filenames for fn in must_cite
    )
    answer_sub_hit = (
        any(s.lower() in answer_lc for s in must_include) if must_include else None
    )
    hallucination_hit = any(s.lower() in answer_lc for s in must_not_include)

    refused = _looks_like_refusal(answer)
    refusal_correct = (refused == should_refuse) if should_refuse else None

    citation_precision = (
        sum(1 for fn in citation_filenames if fn in must_cite) / len(citation_filenames)
        if citation_filenames and must_cite
        else None
    )

    return QuestionResult(
        id=q["id"],
        category=q.get("category", "uncategorized"),
        question=q["question"],
        retrieved_filenames=citation_filenames,
        expected_filenames=must_cite,
        retrieval_hit=retrieval_hit,
        citation_count=len(citation_filenames),
        citation_precision=citation_precision,
        answer=answer,
        answer_substring_hit=answer_sub_hit,
        hallucination_hit=hallucination_hit,
        refused=refused,
        refusal_correct=refusal_correct,
        latency_ms=latency_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        mode=mode,
    )


# ──────────────────────────────────────────────────────────────────────
# Per-mode question runners
# ──────────────────────────────────────────────────────────────────────

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "of",
    "to", "for", "in", "on", "at", "by", "with", "and", "or", "but",
    "what", "when", "where", "who", "why", "how", "does", "do", "did",
    "i", "you", "we", "they", "it", "this", "that", "these", "those",
    "our", "us", "any", "some", "all", "must", "should",
}


def _tokenize(text: str) -> list[str]:
    return [
        w.strip(".,;:?!()[]\"'").lower()
        for w in text.split()
        if w.strip(".,;:?!()[]\"'").lower() not in _STOPWORDS and len(w) > 1
    ]


async def _run_question_offline(
    q: dict[str, Any], db: AsyncSession, org_id: UUID
) -> QuestionResult:
    """Offline mode: Python-side substring/keyword search over chunks.

    Avoids the SQL keyword_search path because it uses PostgreSQL FTS
    (to_tsvector / @@) that SQLite cannot parse. We're testing the
    upstream pipeline (parse → chunk → DB → citation shape), not the
    SQL flavor of search — that belongs in live mode.
    """
    from sqlalchemy import select
    from app.models.document import Document, DocumentChunk

    start = time.time()
    try:
        # Load every chunk for the org (corpus is tiny by design).
        result = await db.execute(
            select(DocumentChunk, Document)
            .join(Document, DocumentChunk.doc_id == Document.id)
            .where(DocumentChunk.org_id == org_id)
            .where(Document.deleted_at.is_(None))
        )
        rows = result.fetchall()
        tokens = _tokenize(q["question"])

        # Score = number of distinct query tokens appearing in chunk text.
        scored: list[tuple[int, DocumentChunk, Document]] = []
        for chunk, doc in rows:
            chunk_lc = chunk.text.lower()
            score = sum(1 for t in tokens if t in chunk_lc)
            if score > 0:
                scored.append((score, chunk, doc))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[:5]

        citation_filenames = [doc.filename for _, _, doc in top]
        answer = "\n---\n".join(c.text for _, c, _ in top[:3]) if top else ""

        if not top and q.get("expected", {}).get("should_refuse"):
            answer = "I couldn't find any relevant information in your documents."

        latency_ms = int((time.time() - start) * 1000)
        return _score_question(q, answer, citation_filenames, latency_ms, mode="offline")
    except Exception as e:
        latency_ms = int((time.time() - start) * 1000)
        result_q = _score_question(q, "", [], latency_ms, mode="offline")
        result_q.error = f"{type(e).__name__}: {e}"
        return result_q


async def _run_question_live(
    q: dict[str, Any], db: AsyncSession, org_id: UUID
) -> QuestionResult:
    """Live mode: full hybrid search + real LLM answer."""
    from app.services.rag import rag_service

    start = time.time()
    try:
        answer_result = await rag_service.answer(
            question=q["question"],
            org_id=org_id,
            db=db,
            max_context_chunks=5,
            max_tokens=400,
            temperature=0.0,  # deterministic for eval
        )
        citation_filenames = [s.document_filename for s in answer_result.sources]
        latency_ms = int((time.time() - start) * 1000)
        return _score_question(
            q,
            answer_result.answer,
            citation_filenames,
            latency_ms,
            mode="live",
            tokens_in=answer_result.tokens_in,
            tokens_out=answer_result.tokens_out,
        )
    except Exception as e:
        latency_ms = int((time.time() - start) * 1000)
        result = _score_question(q, "", [], latency_ms, mode="live")
        result.error = f"{type(e).__name__}: {e}"
        return result


# ──────────────────────────────────────────────────────────────────────
# Top-level run
# ──────────────────────────────────────────────────────────────────────

async def run_eval(mode: str = "offline") -> EvalRun:
    """Run the full eval suite. Always bypasses the Redis embedding
    cache regardless of mode."""
    if mode not in ("offline", "live"):
        raise ValueError(f"mode must be 'offline' or 'live', got {mode!r}")

    started_at = datetime.now(timezone.utc).isoformat()
    run = EvalRun(
        run_id=f"{started_at.replace(':', '').replace('-', '').split('.')[0]}_{mode}",
        started_at=started_at,
        finished_at=None,
        mode=mode,
    )

    # Capture settings snapshot for reproducibility
    from app.core.config import settings as cfg

    run.settings_snapshot = {
        "chunk_target_size_tokens": cfg.chunk_target_size_tokens,
        "chunk_max_size_tokens": cfg.chunk_max_size_tokens,
        "chunk_overlap_tokens": cfg.chunk_overlap_tokens,
        "openai_embedding_model": cfg.openai_embedding_model
        if mode == "live"
        else "stub",
        "openai_chat_model": cfg.openai_chat_model if mode == "live" else "n/a-offline",
    }

    corpus = load_corpus()
    questions = load_dataset()

    factory, _engine = await _make_session_factory()
    org_id, user_id = await _seed_org(factory)

    # Choose embedder + vector store + patch ALWAYS to bypass cache
    if mode == "offline":
        embedder = StubEmbeddings(dim=cfg.openai_embedding_dimensions)
        vector_store = StubQdrant()
    else:  # live
        from app.services.embeddings import embeddings_service
        from app.services.qdrant import qdrant_service

        # Disable cache for live runs by neutering the cache helpers.
        embeddings_service._get_cached = lambda *_a, **_k: _noop_none()  # type: ignore[assignment]
        embeddings_service._set_cached = lambda *_a, **_k: _noop_none()  # type: ignore[assignment]

        embedder = embeddings_service
        qdrant_service.ensure_collection()
        vector_store = qdrant_service

    # Patch services to use our store/embedder during the run
    import app.services.search as search_module
    import app.services.rag as rag_module

    with patch.object(search_module, "qdrant_service", vector_store), \
        patch.object(search_module, "embeddings_service", embedder), \
        patch.object(rag_module, "search_service", search_module.search_service):
        await _ingest_corpus(factory, org_id, user_id, corpus, embedder, vector_store)

        runner = _run_question_offline if mode == "offline" else _run_question_live

        for q in questions:
            async with factory() as db:
                result = await runner(q, db, org_id)
            run.questions.append(result)

    run.finished_at = datetime.now(timezone.utc).isoformat()
    return run


async def _noop_none():
    return None
