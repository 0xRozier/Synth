"""Coordinate search of param_vol.py parameters on the TRAIN window with quick_eval (subprocesses).

    .venv/bin/python research/coord_search.py --comp 24h --every 2 --init '{"nu":5}'
Prints every trial and the best config; appends trials to research/logs/<comp>.jsonl.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRID = {
    "scale": [0.8, 0.9, 1.0, 1.1, 1.2],
    "nu": [0, 3, 4, 5, 7, 10],
    "eta": [0.0, 0.1, 0.2, 0.3, 0.45],
    "hl_short": [30, 60, 120, 240, 480, 1440],
    "tau": [60, 180, 360, 720, 1440, 4320],
    "long_days": [2, 4, 7, 14],
    "shrink": [0.0, 0.3, 0.6, 1.0],
    "context_days": [14, 21, 30],
    "shrink_fine": [0.0, 0.1, 0.2, 0.35],
    "bucket": [30, 60, 120],
}


def run(params: dict, comp: str, every: int, start: str, end: str) -> float:
    env = {**os.environ, "PARAMS": json.dumps(params)}
    out = subprocess.run([sys.executable, str(ROOT / "research/quick_eval.py"), str(ROOT / "research/models/param_vol.py"),
                          "--comp", comp, "--every", str(every), "--start", start, "--end", end],
                         env=env, capture_output=True, text=True, cwd=ROOT)
    line = [ln for ln in out.stdout.splitlines() if " ALL " in ln]
    if not line:
        print(out.stderr[-1500:], file=sys.stderr)
        return float("inf"), {}
    d = ast.literal_eval(line[0].split("ALL", 1)[1].strip().replace("np.float64(", "(" ))
    return float(d["mean_score"]), d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--comp", default="24h")
    ap.add_argument("--every", type=int, default=2)
    ap.add_argument("--init", default="{}")
    ap.add_argument("--keys", default=",".join(GRID))
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--start", default="2026-11-04")
    ap.add_argument("--end", default="2026-11-17")
    a = ap.parse_args()
    log = ROOT / "research/logs" / f"{a.comp}.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    best = json.loads(a.init)
    best_s, d = run(best, a.comp, a.every, a.start, a.end)
    print(f"init {best} -> {best_s} {d}", flush=True)
    for rnd in range(a.rounds):
        improved = False
        for k in a.keys.split(","):
            for v in GRID[k]:
                if best.get(k) == v:
                    continue
                trial = {**best, k: v}
                s, d = run(trial, a.comp, a.every, a.start, a.end)
                with log.open("a") as f:
                    f.write(json.dumps({"params": trial, "score": s, "detail": d, "window": [a.start, a.end], "every": a.every}) + "\n")
                mark = ""
                if s < best_s - 0.05:
                    best, best_s, improved, mark = trial, s, True, " *"
                print(f"r{rnd} {k}={v}: {s:.2f} (rank {d.get('rank') if isinstance(d, dict) else '?'}){mark}", flush=True)
        print(f"round {rnd} best {best} -> {best_s}", flush=True)
        if not improved:
            break
    print("BEST", json.dumps(best), best_s)


if __name__ == "__main__":
    main()
