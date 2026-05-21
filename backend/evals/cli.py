"""CLI for the eval harness.

Examples:
    # offline baseline (deterministic, no API calls)
    python -m evals --offline --baseline

    # offline run compared against a saved baseline
    python -m evals --offline --compare evals/runs/20251215T120000Z_offline.json

    # live run (requires OPENAI_API_KEY + running Qdrant)
    python -m evals --live --baseline
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from evals.harness import EvalRun, run_eval

RUNS_DIR = Path(__file__).parent / "runs"


def _format_pct(x: float | None) -> str:
    return "—  " if x is None else f"{x * 100:5.1f}%"


def _print_summary(run: EvalRun) -> None:
    s = run.summary()
    print()
    print("=" * 60)
    print(f"EVAL RUN  {run.run_id}  [{run.mode}]")
    print("=" * 60)
    print(f"  total              : {s['total']}")
    print(f"  passed             : {s['passed']} / {s['total']}  "
          f"({s['pass_rate'] * 100:.1f}%)")
    print(f"  retrieval recall   : {_format_pct(s['retrieval_recall'])}")
    print(f"  answer-substring   : {_format_pct(s['answer_substring_accuracy'])}")
    print(f"  no-answer refusal  : {_format_pct(s['no_answer_refusal_accuracy'])}")
    halluc = s["hallucinations"]
    print(f"  hallucinations     : {'n/a (offline)' if halluc is None else halluc}")
    print(f"  latency p50/max ms : "
          f"{s['latency_ms_p50']}/{s['latency_ms_max']}")
    print()

    fails = [q for q in run.questions if not q.passed()]
    if fails:
        print(f"FAILED ({len(fails)}):")
        for q in fails:
            tag = "ERR " if q.error else "    "
            print(f"  {tag}{q.id}  [{q.category}]")
            if q.error:
                print(f"         error: {q.error}")
                continue
            if q.expected_filenames and not q.retrieval_hit:
                print(f"         expected one of {q.expected_filenames}, "
                      f"got {q.retrieved_filenames}")
            if q.answer_substring_hit is False:
                print(f"         answer missed required substring")
            if q.hallucination_hit:
                print(f"         answer contained forbidden substring")
            if q.refusal_correct is False:
                msg = "refused but shouldn't" if q.refused else "answered but should refuse"
                print(f"         {msg}")
            if q.answer:
                print(f"         answer: {q.answer[:120]!r}")
        print()


def _diff_summary(prev: dict[str, Any], curr: dict[str, Any]) -> None:
    print("DIFF vs baseline:")
    keys = [
        "pass_rate",
        "retrieval_recall",
        "answer_substring_accuracy",
        "no_answer_refusal_accuracy",
    ]
    for k in keys:
        pv, cv = prev.get(k), curr.get(k)
        if pv is None or cv is None:
            arrow = "—"
            delta = "—"
        else:
            delta_v = cv - pv
            arrow = "↑" if delta_v > 1e-9 else ("↓" if delta_v < -1e-9 else "·")
            delta = f"{delta_v * 100:+.1f}pp"
        prev_s = _format_pct(pv)
        curr_s = _format_pct(cv)
        print(f"  {k:32s} {prev_s} → {curr_s}  {arrow} {delta}")
    halluc_prev = prev.get("hallucinations")
    halluc_curr = curr.get("hallucinations")
    if halluc_prev is None and halluc_curr is None:
        print(f"  {'hallucinations':32s} n/a (both offline)")
    else:
        hp = "n/a" if halluc_prev is None else f"{halluc_prev:>6}"
        hc = "n/a" if halluc_curr is None else f"{halluc_curr:>6}"
        if halluc_prev is None or halluc_curr is None:
            arrow = "—"
        else:
            arrow = "↑" if halluc_curr > halluc_prev else ("↓" if halluc_curr < halluc_prev else "·")
        print(f"  {'hallucinations':32s} {hp} → {hc}  {arrow}")
    print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--offline", action="store_true", help="Stubbed mode (default)"
    )
    mode_group.add_argument(
        "--live", action="store_true", help="Real OpenAI + Qdrant"
    )
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="Save this run as the new baseline (writes JSON to runs/)",
    )
    parser.add_argument(
        "--compare",
        metavar="PATH",
        help="Compare this run's summary against a previous run JSON",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="(Live mode only) bypass the Redis embedding cache. "
        "Offline mode always bypasses caches.",
    )
    parser.add_argument(
        "--fail-under",
        type=float,
        default=None,
        metavar="PASS_RATE",
        help="Exit non-zero if pass_rate < this value (0.0–1.0). "
        "Use in CI to gate on eval health.",
    )
    args = parser.parse_args(argv)

    mode = "live" if args.live else "offline"

    if mode == "live" and not args.no_cache:
        # We always bypass cache in live mode per the ground rule
        # ("cache aggressively but make caching opt-out for eval runs"),
        # but make the side effect obvious to the user.
        print("(live mode: Redis embedding cache is bypassed for this run)")

    run = asyncio.run(run_eval(mode=mode))
    _print_summary(run)

    out_path: Path | None = None
    if args.baseline:
        RUNS_DIR.mkdir(exist_ok=True)
        out_path = RUNS_DIR / f"{run.run_id}.json"
        out_path.write_text(json.dumps(run.to_dict(), indent=2), encoding="utf-8")
        print(f"baseline written: {out_path}")

    if args.compare:
        compare_path = Path(args.compare)
        if not compare_path.exists():
            print(f"error: comparison file not found: {compare_path}", file=sys.stderr)
            return 2
        prev = json.loads(compare_path.read_text(encoding="utf-8"))
        _diff_summary(prev["summary"], run.summary())

    if args.fail_under is not None:
        if run.summary()["pass_rate"] < args.fail_under:
            print(
                f"FAIL: pass_rate {run.summary()['pass_rate']:.3f} "
                f"< --fail-under {args.fail_under}",
                file=sys.stderr,
            )
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
