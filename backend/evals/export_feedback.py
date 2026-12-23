"""Export low-rated RAG feedback into eval golden-set format."""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import yaml
from app.core.config import settings
from app.models.logs import RAGLog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


async def fetch_low_rated(
    db: AsyncSession,
    *,
    max_score: int = 0,
    limit: int = 100,
) -> list[RAGLog]:
    result = await db.execute(
        select(RAGLog)
        .where(RAGLog.feedback_score.is_not(None))
        .where(RAGLog.feedback_score <= max_score)
        .order_by(RAGLog.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


def to_golden_entries(logs: list[RAGLog]) -> list[dict]:
    entries: list[dict] = []
    for log in logs:
        entries.append(
            {
                "id": f"feedback-{str(log.id)[:8]}",
                "category": "feedback_export",
                "question": log.question[:500],
                "expected_answer_contains": [],
                "notes": f"trace_id={log.trace_id} feedback={log.feedback_score}",
                "source_trace_id": log.trace_id,
                "rag_log_id": str(log.id),
            }
        )
    return entries


async def run_export(output: Path, max_score: int, limit: int) -> int:
    engine = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        logs = await fetch_low_rated(db, max_score=max_score, limit=limit)
    await engine.dispose()

    payload = {
        "exported_at": datetime.now(UTC).isoformat(),
        "count": len(logs),
        "questions": to_golden_entries(logs),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix in {".yaml", ".yml"}:
        output.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    else:
        output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return len(logs)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export low-rated RAG feedback to eval set")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("evals/feedback_export.yaml"),
    )
    parser.add_argument(
        "--max-score", type=int, default=0, help="Include scores <= this (0 = down only)"
    )
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    count = asyncio.run(run_export(args.output, args.max_score, args.limit))
    print(f"Exported {count} feedback entries to {args.output}")


if __name__ == "__main__":
    main()
