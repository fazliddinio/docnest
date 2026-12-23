#!/usr/bin/env python3
"""Command line entry point for the RAG evaluation.

python -m evals                      # offline: free, repeatable, no API key
python -m evals --live               # real models, needs OPENAI_API_KEY
python -m evals --fail-under 0.8     # exit 1 below this pass rate
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Allow `python evals/run_eval.py` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.harness import RESULTS_DIR, render_markdown, run_eval, write_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DocNest RAG evaluation")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="no API calls (default)")
    mode.add_argument("--live", action="store_true", help="use the configured models")
    parser.add_argument("--output-dir", type=Path, help="default: evals/results/<run id>/")
    parser.add_argument(
        "--fail-under", type=float, metavar="RATE", help="exit 1 below this pass rate (0-1)"
    )
    args = parser.parse_args(argv)

    run = asyncio.run(run_eval(mode="live" if args.live else "offline"))
    metrics = run.aggregate_metrics()
    json_path, md_path = write_report(run, args.output_dir or RESULTS_DIR / run.run_id)
    print(render_markdown(run))
    print(f"Wrote {json_path} and {md_path}")

    if metrics["errors"]:
        print(f"FAIL: {metrics['errors']} question(s) raised an error", file=sys.stderr)
        return 1
    if args.fail_under is not None and metrics["pass_rate"] < args.fail_under:
        print(f"FAIL: pass rate {metrics['pass_rate']:.2f} < {args.fail_under}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
