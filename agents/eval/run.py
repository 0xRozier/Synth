#!/usr/bin/env python3
"""Local evaluation harness for SN50 (Synth): the single source of truth for scores.

Contract (agents/eval/README.md):
    python agents/eval/run.py --candidate DIR --out FILE [--split dev|holdout]
    - DIR holds modeling.py exposing simulate() (synth-lib benchmark contract)
    - FILE receives {"score": float (higher is better, 0-100), "metrics": {...}}
    - exit 0 on success, non-zero on failure

The score is the synth-lib benchmark Score replayed on a fixed historical window against the
archived field of real miners (see synth_eval.py). `--split dev` is what `agentctl evaluate` uses;
`--split holdout` is reserved for the orchestrator before flagging a candidate for publication.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--split", default=None, help="dev (default, from config.json) or holdout")
    a = ap.parse_args()
    candidate, out = a.candidate.resolve(), a.out.resolve()

    import synth_eval  # imported late: it chdirs into data/ and sets the offline env

    split = a.split or synth_eval.CONFIG["score_split"]
    t0 = time.time()
    work = synth_eval.ROOT / "data" / "work"

    def log(msg: str) -> None:
        print(f"[{time.time() - t0:7.1f}s] {msg}", file=sys.stderr, flush=True)

    try:
        res = synth_eval.evaluate(candidate, split, work, log)
    except Exception as exc:
        print(f"evaluation failed: {exc!r}", file=sys.stderr)
        return 1
    out.write_text(json.dumps({"score": res["score"],
                               "metrics": {k: v for k, v in res.items() if k != "score"} |
                               {"seconds": round(time.time() - t0, 1)}}, indent=2, default=str) + "\n")
    log(f"score={res['score']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
