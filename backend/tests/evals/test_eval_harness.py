"""End-to-end tests for the RAG eval harness."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

EVALS_DIR = Path(__file__).resolve().parents[2] / "evals"


def test_corpus_has_mixed_formats():
    corpus = EVALS_DIR / "corpus"
    suffixes = {p.suffix for p in corpus.iterdir() if p.is_file() and not p.name.startswith(".")}
    assert ".txt" in suffixes
    assert ".pdf" in suffixes
    assert ".docx" in suffixes
    assert len([p for p in corpus.iterdir() if p.is_file()]) >= 8


def test_golden_set_has_twenty_questions():
    import yaml

    data = yaml.safe_load((EVALS_DIR / "golden_set.yaml").read_text(encoding="utf-8"))
    assert len(data["questions"]) == 20


@pytest.mark.asyncio
async def test_run_eval_offline_end_to_end(tmp_path):
    from evals.harness import load_corpus, load_golden_set, run_eval, write_report

    corpus = load_corpus()
    assert len(corpus) >= 8
    assert len(load_golden_set()) == 20

    run = await run_eval(mode="offline")
    assert run.finished_at is not None
    assert len(run.questions) == 20

    metrics = run.aggregate_metrics()
    assert metrics["total_questions"] == 20
    assert metrics["retrieval"]["recall_at_5"] is not None
    assert metrics["generation"]["faithfulness"] is not None
    assert metrics["latency_ms"]["stages"]["parse"]["p50"] is not None

    json_path, md_path = write_report(run, tmp_path / "results")
    assert json_path.exists()
    assert md_path.exists()
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["mode"] == "offline"
    assert "metrics" in payload


@pytest.mark.asyncio
async def test_refusals_come_from_the_system_not_from_the_labels(monkeypatch):
    """The harness must not peek at `should_refuse` when producing an answer."""
    import copy

    from evals import harness

    questions = harness.load_golden_set()
    flipped = copy.deepcopy(questions)
    for q in flipped:
        q["expected"]["should_refuse"] = not q["expected"].get("should_refuse", False)

    normal = await harness.run_eval()
    monkeypatch.setattr(harness, "load_golden_set", lambda: flipped)
    with_flipped_labels = await harness.run_eval()

    assert all(q.error is None for q in normal.questions)
    assert [q.refused for q in normal.questions] == [
        q.refused for q in with_flipped_labels.questions
    ]
    assert with_flipped_labels.aggregate_metrics()["pass_rate"] < 0.5


def test_run_eval_cli_offline(tmp_path, monkeypatch):
    from evals import run_eval as cli_module

    monkeypatch.setattr(
        cli_module,
        "RESULTS_DIR",
        tmp_path / "results",
    )
    rc = cli_module.main(["--offline", "--output-dir", str(tmp_path / "out")])
    assert rc == 0
    assert (tmp_path / "out" / "metrics.json").exists()
    assert (tmp_path / "out" / "report.md").exists()
