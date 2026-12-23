"""RAG evaluation harness: ingest the corpus, ask the golden questions, score the results.

Both modes run the production code path (parsing, chunking, indexing, hybrid search,
reranking, `rag_service.answer`) against in-memory SQLite and an in-memory Qdrant.

offline  hashed bag-of-words embeddings and extractive answers. Free and repeatable; it
         measures parsing, chunking, retrieval and citation plumbing, not an LLM.
live     the configured embedding and chat models, plus an LLM judge. Needs API keys.
"""

from __future__ import annotations

import json
import statistics
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import patch
from uuid import UUID, uuid4

import yaml
from app.core.config import settings
from app.core.database import Base
from app.models.document import DocStatus, Document
from app.models.organization import Organization
from app.models.user import User
from app.services.embeddings import EmbeddingsService, embeddings_service
from app.services.qdrant import qdrant_service
from app.services.rag import rag_service
from app.services.search import search_service
from app.tasks import document_tasks
from openai import AsyncOpenAI
from qdrant_client import AsyncQdrantClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from evals.judge import (
    answer_relevance_proxy,
    citation_accuracy,
    faithfulness_proxy,
    llm_judge_faithfulness,
    recall_at_k,
    reciprocal_rank,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

EVALS_DIR = Path(__file__).parent
CORPUS_DIR = EVALS_DIR / "corpus"
GOLDEN_SET_PATH = EVALS_DIR / "golden_set.yaml"
RESULTS_DIR = EVALS_DIR / "results"

MIME_BY_SUFFIX = {
    ".txt": "text/plain",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

SessionFactory = async_sessionmaker[AsyncSession]


@dataclass
class QuestionResult:
    """Scores for one golden question."""

    id: str
    category: str
    question: str
    should_refuse: bool
    refused: bool = False
    has_expected_fact: bool = False
    recall_at_1: float | None = None
    recall_at_5: float | None = None
    mrr: float | None = None
    faithfulness: float | None = None
    answer_relevance: float | None = None
    citation_accuracy: float | None = None
    latency_ms: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    answer: str = ""
    error: str | None = None

    @property
    def passed(self) -> bool:
        """Refused exactly when it should; otherwise found, stated and cited the fact."""
        if self.error or self.refused != self.should_refuse:
            return False
        if self.should_refuse:
            return True
        return (
            self.recall_at_5 == 1.0
            and self.has_expected_fact
            and (self.citation_accuracy or 0.0) >= 0.5
        )


@dataclass
class EvalRun:
    """All results of one run."""

    run_id: str
    mode: str
    started_at: str
    config: dict[str, Any]
    finished_at: str | None = None
    questions: list[QuestionResult] = field(default_factory=list)
    stage_ms: dict[str, list[float]] = field(
        default_factory=lambda: {"parse": [], "index": [], "retrieve": [], "answer": []}
    )

    def aggregate_metrics(self) -> dict[str, Any]:
        answerable = [q for q in self.questions if not q.should_refuse]
        unanswerable = [q for q in self.questions if q.should_refuse]
        tokens_in = sum(q.tokens_in for q in self.questions)
        tokens_out = sum(q.tokens_out for q in self.questions)
        price = settings.llm_pricing_per_1k_tokens.get(settings.openai_chat_model, {})
        cost = (tokens_in * price.get("input", 0.0) + tokens_out * price.get("output", 0.0)) / 1000

        def mean(name: str) -> float | None:
            values = [v for q in answerable if (v := getattr(q, name)) is not None]
            return round(statistics.fmean(values), 3) if values else None

        return {
            "total_questions": len(self.questions),
            "passed": sum(q.passed for q in self.questions),
            "pass_rate": sum(q.passed for q in self.questions) / max(len(self.questions), 1),
            "answerable": {
                "passed": sum(q.passed for q in answerable),
                "total": len(answerable),
            },
            "unanswerable": {
                "correctly_refused": sum(q.passed for q in unanswerable),
                "total": len(unanswerable),
            },
            "errors": sum(q.error is not None for q in self.questions),
            "retrieval": {
                "recall_at_1": mean("recall_at_1"),
                "recall_at_5": mean("recall_at_5"),
                "mrr": mean("mrr"),
            },
            "generation": {
                "faithfulness": mean("faithfulness"),
                "answer_relevance": mean("answer_relevance"),
                "citation_accuracy": mean("citation_accuracy"),
            },
            "latency_ms": {
                "query": _percentiles([q.latency_ms for q in self.questions]),
                "stages": {name: _percentiles(ms) for name, ms in self.stage_ms.items()},
            },
            "cost_usd": round(cost, 6),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "config": self.config,
            "metrics": self.aggregate_metrics(),
            "questions": [
                {**asdict(q), "passed": q.passed, "answer": q.answer[:300]} for q in self.questions
            ],
        }


def _percentiles(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"p50": None, "p95": None}
    ordered = sorted(values)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    return {"p50": round(statistics.median(ordered), 1), "p95": round(p95, 1)}


# ── Inputs ───────────────────────────────────────────────────────────


def load_corpus() -> dict[str, tuple[bytes, str]]:
    """Return {filename: (raw bytes, MIME type)}."""
    return {
        path.name: (path.read_bytes(), MIME_BY_SUFFIX[path.suffix])
        for path in sorted(CORPUS_DIR.iterdir())
        if path.suffix in MIME_BY_SUFFIX
    }


def load_golden_set() -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = yaml.safe_load(GOLDEN_SET_PATH.read_text(encoding="utf-8"))[
        "questions"
    ]
    return questions


# ── Environment ──────────────────────────────────────────────────────


@contextmanager
def _isolated_services(mode: str) -> Iterator[None]:
    """Point the app's services at throwaway stores, with caches off."""
    if mode == "offline":
        with patch.object(settings, "embedding_provider", "local"):
            embedder = EmbeddingsService()
        api_key = ""
    else:
        embedder = embeddings_service
        api_key = settings.openai_api_key

    with (
        patch.multiple(
            settings,
            openai_api_key=api_key,
            embedding_cache_enabled=False,
            rag_response_cache_enabled=False,
            semantic_search_cache_enabled=False,
        ),
        patch.multiple(
            embeddings_service,
            use_local=embedder.use_local,
            model=embedder.model,
            client=embedder.client,
        ),
        patch.multiple(
            qdrant_service,
            collection_name="docnest_eval",
            _async_client=AsyncQdrantClient(location=":memory:"),
        ),
    ):
        yield


async def _create_database() -> SessionFactory:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return async_sessionmaker(engine, expire_on_commit=False)


async def _ingest_corpus(sessions: SessionFactory, run: EvalRun) -> UUID:
    """Index every corpus file with the worker's own parse and index steps."""
    user = User(
        id=uuid4(), email="eval@example.com", password_hash="-", name="Eval", is_active=True
    )
    org = Organization(id=uuid4(), name="Eval", slug="eval", created_by_user_id=user.id)
    async with sessions() as db:
        db.add_all([user, org])
        await db.commit()

    for filename, (raw, mime_type) in load_corpus().items():
        doc_id = uuid4()
        async with sessions() as db:
            db.add(
                Document(
                    id=doc_id,
                    org_id=org.id,
                    uploaded_by_user_id=user.id,
                    filename=filename,
                    original_filename=filename,
                    storage_key=f"{org.id}/{doc_id}/{filename}",
                    storage_bucket="eval",
                    mime_type=mime_type,
                    size_bytes=len(raw),
                    status=DocStatus.UPLOADED,
                )
            )
            await db.commit()

        with (
            patch.object(document_tasks, "get_async_session", lambda: sessions),
            patch.object(document_tasks.storage_service, "download_file", return_value=raw),
        ):
            for stage, step in (
                ("parse", document_tasks._parse_document),
                ("index", document_tasks._index_document),
            ):
                started = time.perf_counter()
                result = await step(doc_id)
                run.stage_ms[stage].append((time.perf_counter() - started) * 1000)
                if result["status"] != "success":
                    raise RuntimeError(f"{stage} failed for {filename}: {result['message']}")
    return org.id


# ── Questions ────────────────────────────────────────────────────────


async def _run_question(
    q: dict[str, Any], db: AsyncSession, org_id: UUID, run: EvalRun
) -> QuestionResult:
    expected = q.get("expected", {})
    facts: list[str] = expected.get("answer_must_include_any") or []
    forbidden: list[str] = expected.get("answer_must_not_include") or []
    supporting: list[str] = expected.get("supporting_chunk_contains_any") or facts
    relevant_files: list[str] = expected.get("must_cite_filenames") or []
    out = QuestionResult(
        id=q["id"],
        category=q.get("category", "uncategorized"),
        question=q["question"],
        should_refuse=bool(expected.get("should_refuse", False)),
    )

    try:
        started = time.perf_counter()
        ranked = await search_service.hybrid_search(q["question"], org_id, limit=8, db=db)
        run.stage_ms["retrieve"].append((time.perf_counter() - started) * 1000)

        started = time.perf_counter()
        result = await rag_service.answer(q["question"], org_id, db, temperature=0.0)
        out.latency_ms = (time.perf_counter() - started) * 1000
        run.stage_ms["answer"].append(out.latency_ms)

        out.answer = result.answer
        out.refused = result.refused
        out.tokens_in = result.tokens_in or 0
        out.tokens_out = result.tokens_out or 0
        if out.should_refuse:
            return out

        filenames = [item.document_filename for item in ranked]
        out.recall_at_1 = recall_at_k(filenames, relevant_files, 1)
        out.recall_at_5 = recall_at_k(filenames, relevant_files, 5)
        out.mrr = reciprocal_rank(filenames, relevant_files)
        if out.refused:
            return out

        answer = result.answer.lower()
        cited = [source.text for source in result.sources]
        out.has_expected_fact = not facts or any(f.lower() in answer for f in facts)
        out.answer_relevance = answer_relevance_proxy(q["question"], result.answer, facts)
        out.citation_accuracy = citation_accuracy(cited, supporting)
        if run.mode == "live":
            # Offline answers quote whole chunks, so a "wrong" number that happens to sit
            # in the same paragraph says nothing about the system
            if any(f.lower() in answer for f in forbidden):
                out.has_expected_fact = False
            judge = AsyncOpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)
            out.faithfulness = await llm_judge_faithfulness(
                judge, settings.openai_chat_model, q["question"], result.answer, cited
            )
        else:
            out.faithfulness = faithfulness_proxy(result.answer, cited)
    except Exception as exc:
        out.error = f"{type(exc).__name__}: {exc}"
    return out


async def run_eval(mode: str = "offline") -> EvalRun:
    if mode not in ("offline", "live"):
        raise ValueError(f"mode must be 'offline' or 'live', got {mode!r}")

    started_at = datetime.now(UTC)
    with _isolated_services(mode):
        run = EvalRun(
            run_id=f"{started_at:%Y%m%dT%H%M%SZ}_{mode}",
            mode=mode,
            started_at=started_at.isoformat(timespec="seconds"),
            config={
                "embedding_model": embeddings_service.model,
                "chat_model": settings.openai_chat_model if mode == "live" else "none (extractive)",
                "reranker": settings.search_reranker,
                "chunk_target_size_tokens": settings.chunk_target_size_tokens,
                "chunk_overlap_tokens": settings.chunk_overlap_tokens,
                "min_relevance_score": settings.rag_min_relevance_score,
                "corpus_files": len(load_corpus()),
            },
        )
        sessions = await _create_database()
        org_id = await _ingest_corpus(sessions, run)
        for question in load_golden_set():
            async with sessions() as db:
                run.questions.append(await _run_question(question, db, org_id, run))

    run.finished_at = datetime.now(UTC).isoformat(timespec="seconds")
    return run


# ── Report ───────────────────────────────────────────────────────────


def write_report(run: EvalRun, out_dir: Path) -> tuple[Path, Path]:
    """Write metrics.json and report.md; return their paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "metrics.json"
    md_path = out_dir / "report.md"
    json_path.write_text(json.dumps(run.to_dict(), indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(run), encoding="utf-8")
    return json_path, md_path


def render_markdown(run: EvalRun) -> str:
    m = run.aggregate_metrics()
    retrieval, generation = m["retrieval"], m["generation"]
    lines = [f"# RAG eval: {run.mode}", ""]
    if run.mode == "offline":
        lines += [
            "> **No language model was used.** Embeddings are a hashed bag of words and the",
            "> answer is the retrieved text itself. This run checks parsing, chunking,",
            "> retrieval, refusal and citations; it says nothing about LLM answer quality.",
            "",
        ]
    lines += [
        f"Run `{run.run_id}` · embeddings `{run.config['embedding_model']}` · "
        f"chat model `{run.config['chat_model']}` · reranker `{run.config['reranker']}`",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Passed | {m['passed']}/{m['total_questions']} |",
        f"| Answerable questions passed | {m['answerable']['passed']}/{m['answerable']['total']} |",
        "| Unanswerable questions refused | "
        f"{m['unanswerable']['correctly_refused']}/{m['unanswerable']['total']} |",
        f"| Recall@1 / Recall@5 | {_num(retrieval['recall_at_1'])} / "
        f"{_num(retrieval['recall_at_5'])} |",
        f"| MRR | {_num(retrieval['mrr'])} |",
        f"| Citation accuracy | {_num(generation['citation_accuracy'])} |",
        f"| Answer relevance (proxy) | {_num(generation['answer_relevance'])} |",
        f"| Faithfulness | {_num(generation['faithfulness'])}"
        f"{' (trivial: answers are quotes)' if run.mode == 'offline' else ''} |",
        f"| Query latency p50 / p95 | {_num(m['latency_ms']['query']['p50'])} / "
        f"{_num(m['latency_ms']['query']['p95'])} ms |",
        f"| Cost | ${m['cost_usd']:.4f} |",
        "",
        "| Question | Category | Result |",
        "|---|---|---|",
    ]
    lines += [f"| {q.id} | {q.category} | {_verdict(q)} |" for q in run.questions]
    return "\n".join(lines) + "\n"


def _verdict(q: QuestionResult) -> str:
    if q.passed:
        return "pass"
    if q.error:
        return f"**error**: {q.error}"
    if q.should_refuse:
        return "**fail**: answered, should have refused"
    if q.refused:
        return "**fail**: refused an answerable question"
    if q.recall_at_5 != 1.0:
        return "**fail**: expected document not retrieved"
    return "**fail**: expected fact not stated or not cited"


def _num(value: float | None) -> str:
    return "n/a" if value is None else f"{value:g}"
