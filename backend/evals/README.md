# DocNest RAG Eval Suite

Minimal in-tree harness for regression-testing the parse → chunk →
embed → retrieve → answer pipeline. Built per the ground rule
*"eval before/after for any chunking, embeddings, or prompt change."*

## What's here

```
backend/evals/
├── README.md              this file
├── __init__.py
├── __main__.py            so `python -m evals` works
├── cli.py                 argparse + summary printer + diff
├── harness.py             ingestion, scoring, run-orchestration
├── corpus/                4 synthetic .txt fixtures (~5KB)
├── dataset.yaml           15 golden Q&A pairs
└── runs/                  baseline + comparison JSONs (git-tracked)
```

## Two modes

| | offline (default) | live |
|---|---|---|
| Embeddings | Deterministic SHA256 stub | Real OpenAI |
| Vector store | In-memory stub | Real Qdrant |
| LLM | None — "answer" is concatenated top-3 chunks | Real OpenAI |
| Redis embedding cache | bypassed (no cache used) | **bypassed** (rule: opt-out for eval) |
| What it validates | parse, chunk, DB persistence, citation shape, **keyword-style retrieval recall**, **answer-substring presence** | everything above + semantic retrieval + LLM answer quality + hallucination rate + refusal correctness |
| Cost | free, ~2s | a few cents per run, ~30s |
| When to run | CI, every commit | manually before/after any change to `chunking.py`, `embeddings.py`, `rag.py`, prompts, or RAG-relevant deps |

Offline mode does **Python-side substring matching** over the indexed
chunks instead of calling `search_service.keyword_search`. The SQL
keyword path uses PostgreSQL FTS (`to_tsvector`/`@@`) and doesn't run
on SQLite, so testing it offline would either need Postgres in CI or
a SQLite fallback. The substring matcher is good enough to catch the
plumbing regressions offline mode is designed for; the real keyword
SQL is exercised by `tests/test_api_search.py` (currently
`@pytest.mark.skip` against SQLite — known DEFECT to address).

## Quick start

```bash
# from backend/
python -m evals --offline                    # run, print summary
python -m evals --offline --baseline         # also save JSON to runs/
python -m evals --offline --compare runs/20251215T120000_offline.json
python -m evals --offline --fail-under 0.90  # exit 1 if pass_rate < 90%

# live mode (needs OPENAI_API_KEY, QDRANT_URL, running Qdrant)
python -m evals --live --baseline
```

## Dataset

15 questions across 5 categories — see `dataset.yaml` for full schema.

| Category | Count | What it tests |
|---|---|---|
| `single_doc` | 9 | Basic retrieval + answer extraction |
| `multi_doc_candidate` | 1 | Picking the right doc when multiple mention the topic |
| `no_answer` | 3 | Hallucination guard — model must refuse, not confabulate (only meaningful in live mode) |
| `paraphrase` | 1 | Semantic match — question wording differs from source text |
| `table_fact` | 1 | Chunking preserves row distinctions in tabular content |

## Adding new questions

Append to `dataset.yaml`. Schema is documented at the top of the file.
Re-run with `--baseline` to refresh the regression target. Keep
`answer_must_include_any` tight — substring matches must reflect
real facts, not just any plausible word.

## Metrics

| Field | What it measures | Offline | Live |
|---|---|:-:|:-:|
| `pass_rate` | Total passed / total questions | ✓ | ✓ |
| `retrieval_recall` | Fraction of Qs whose expected filename appears in citations | ✓ | ✓ |
| `answer_substring_accuracy` | Fraction of Qs where an `answer_must_include_any` matches | ✓ | ✓ |
| `no_answer_refusal_accuracy` | For `should_refuse` Qs, fraction the model correctly refused | — | ✓ |
| `hallucinations` | Count of `answer_must_not_include` violations | — | ✓ |
| `latency_ms_p50` / `max` | Wall time per question | ✓ | ✓ |

Offline mode suppresses hallucination + refusal scores because the
"answer" is raw chunk text (always contains surrounding context that
would false-positive a hallucination check, and no LLM to refuse).

## Cache opt-out

Both modes bypass the Redis embedding cache. Offline mode uses an
in-process stub embedder so cache is N/A. Live mode neutralises
`embeddings_service._get_cached` / `_set_cached` to no-ops for the
duration of the run, so changes you're trying to measure aren't
masked by stale cached vectors.

## Current baseline

See the most recent JSON in `runs/`. As of the initial commit:

| | offline |
|---|---|
| total | 15 |
| passed | 15 (100.0%) |
| retrieval_recall | 100.0% |
| answer_substring_accuracy | 100.0% |
| latency p50/max | ~2 ms / ~2 ms |

(Live baseline pending — needs `OPENAI_API_KEY` to run.)
