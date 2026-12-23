# Evaluation

The eval answers one question: did a change to chunking, retrieval or prompts make things better or
worse? It ingests a small corpus, asks 20 questions with known answers, and scores the results.

Both modes run the production code (parsing, chunking, indexing, hybrid search, reranking and
`rag_service.answer`) against in-memory SQLite and an in-memory Qdrant. No services are needed.

| | Offline (default) | Live |
|---|---|---|
| Command | `make eval` | `make eval-live` |
| Embeddings | hashed bag of words | configured OpenAI-compatible model |
| Answers | quotes of the top passages | configured chat model |
| Faithfulness | trivially 1, since answers are quotes | judged by the model |
| Cost | none | API calls |
| Good for | catching regressions in parsing, retrieval, citations | judging answer quality |

On SQLite, keyword search uses a simple term match instead of Postgres full-text search, so the eval
does not measure Postgres ranking.

## Files

```
backend/evals/
├── corpus/                    9 synthetic documents (.txt, .pdf, .docx)
├── golden_set.yaml            questions, expected facts and expected sources
├── harness.py                 ingest, ask, aggregate, report
├── judge.py                   scoring functions
├── run_eval.py                command line
├── export_feedback.py         turns low-rated answers into draft questions
└── results/offline_baseline/  the published run
```

Other runs are written to `results/<run id>/` and ignored by git.

## Scoring

A question that has an answer passes when all of these hold:

1. the expected file is in the top five results,
2. the answer contains the expected fact,
3. citation accuracy is at least 0.5.

A question without an answer passes only if the app refuses.

| Metric | Meaning |
|---|---|
| `recall_at_1`, `recall_at_5` | the expected file is in the top 1 or 5 results |
| `mrr` | mean of 1 / rank of the expected file |
| `citation_accuracy` | 0.55 if any cited passage contains the fact, plus 0.45 × the share that do |
| `answer_relevance` | word overlap with the question and the expected fact (a proxy) |
| `faithfulness` | share of answer words found in the cited passages; judged by the model in live mode |

## Current baseline

Offline, 17 of 20: every answerable question passes and none of the three unanswerable ones is
refused. Those three share vocabulary with the documents ("What was Q4 revenue?" against a Q3 report),
so their relevance score is high. Raising the threshold enough to catch them would also refuse
questions that do have answers. A language model is needed for this step, and no live run has been
published yet.

## Comparing a change

```bash
cd backend
uv run python -m evals --output-dir evals/results/before
# make the change
uv run python -m evals --output-dir evals/results/after
diff evals/results/before/report.md evals/results/after/report.md
```

`--fail-under 0.85` makes the command exit with an error below that pass rate. It also exits with an
error if any question raises an exception.

## Adding a question

Add an entry to `golden_set.yaml`, and a file to `corpus/` if it needs one:

```yaml
- id: q21_remote_work
  category: single_doc
  question: "How many days per week can employees work remotely?"
  expected:
    must_cite_filenames: ["hr_faq.docx"]
    answer_must_include_any: ["three days", "3 days"]
    supporting_chunk_contains_any: ["three days", "3 days"]
```

For a question that must be refused, set `should_refuse: true`.
