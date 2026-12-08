#!/usr/bin/env python3
"""agentctl: shared bookkeeping for the orchestrator, workers and watcher.

Everything lives in git-tracked files under agents/, so any fresh session can
pick up where the previous one stopped. Standard library only.

Commands
  new TITLE [--priority N] [--body TEXT]   add a hypothesis to the backlog
  list [--status S]                        list hypotheses
  claim ID --by NAME                       mark a hypothesis as being worked on
  close ID --status done|abandoned         close a hypothesis
  evaluate ID [--split holdout]            run agents/eval/run.py on experiments/ID/candidate and record
                                           (holdout: orchestrator only, writes holdout.json, never result.json)
  record ID --score X --verdict V          record a result by hand (only for --verdict error)
  status [--write]                         summary; --write refreshes the table in STATE.md
  budget                                   remaining budget today; exit 1 if exhausted
  lock-eval                                write agents/eval.lock (human only)
  check-eval                               exit 1 if agents/eval/ differs from agents/eval.lock
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # agents/
BACKLOG = ROOT / "backlog"
EXPERIMENTS = ROOT / "experiments"
EVAL_DIR = ROOT / "eval"
EVAL_LOCK = ROOT / "eval.lock"
STATE = ROOT / "STATE.md"
CONFIG = ROOT / "config.json"
STATUSES = ("open", "claimed", "done", "abandoned")
VERDICTS = ("improved", "no_gain", "error")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def config() -> dict:
    return json.loads(CONFIG.read_text())


# ---------- hypotheses (markdown with a small front matter) ----------

def parse(path: Path) -> tuple[dict, str]:
    text = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        raise SystemExit(f"{path}: missing front matter")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, m.group(2)


def write(path: Path, meta: dict, body: str) -> None:
    head = "\n".join(f"{k}: {v}" for k, v in meta.items())
    path.write_text(f"---\n{head}\n---\n{body}")


def hyp_path(hid: str) -> Path:
    p = BACKLOG / f"{hid}.md"
    if not p.exists():
        raise SystemExit(f"unknown hypothesis {hid}")
    return p


def all_hyps() -> list[tuple[Path, dict]]:
    out = []
    for p in sorted(BACKLOG.glob("H-*.md")):
        out.append((p, parse(p)[0]))
    return out


def cmd_new(a):
    nums = [int(p.stem[2:]) for p, _ in all_hyps()]
    hid = f"H-{(max(nums) + 1) if nums else 1:04d}"
    meta = {"id": hid, "title": a.title.replace("\n", " "), "status": "open",
            "priority": str(a.priority), "created": now(), "claimed_by": "", "claimed_at": ""}
    body = "\n## Hypothèse\n" + (a.body or "_à préciser_") + \
        "\n\n## Pourquoi ça pourrait marcher\n\n## Comment le tester\n\n## Critère d'arrêt\n"
    write(BACKLOG / f"{hid}.md", meta, body)
    print(hid)


def cmd_list(a):
    rows = [(m.get("priority", "3"), m["id"], m["status"], m["title"]) for _, m in all_hyps()
            if not a.status or m["status"] == a.status]
    for pr, hid, st, title in sorted(rows, key=lambda r: (r[2] != "open", r[0], r[1])):
        print(f"{hid}  p{pr}  {st:<9}  {title}")


def cmd_claim(a):
    p = hyp_path(a.id)
    meta, body = parse(p)
    if meta["status"] != "open":
        raise SystemExit(f"{a.id} is {meta['status']}, not open")
    meta.update(status="claimed", claimed_by=a.by, claimed_at=now())
    write(p, meta, body)
    (EXPERIMENTS / a.id / "candidate").mkdir(parents=True, exist_ok=True)
    notes = EXPERIMENTS / a.id / "notes.md"
    if not notes.exists():
        notes.write_text(f"# {a.id} — {meta['title']}\n\nWorker: {a.by}\nDébut: {meta['claimed_at']}\n\n## Journal\n")
    print(f"claimed {a.id}; work in agents/experiments/{a.id}/")


def cmd_close(a):
    p = hyp_path(a.id)
    meta, body = parse(p)
    meta["status"] = a.status
    write(p, meta, body)
    print(f"{a.id} -> {a.status}")


# ---------- eval integrity ----------

def eval_hash() -> str:
    h = hashlib.sha256()
    for f in sorted(EVAL_DIR.rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            h.update(str(f.relative_to(EVAL_DIR)).encode())
            h.update(b"\0")
            h.update(f.read_bytes())
    return h.hexdigest()


def cmd_lock_eval(a):
    EVAL_LOCK.write_text(eval_hash() + "\n")
    print("eval.lock written:", EVAL_LOCK.read_text().strip())


def eval_ok() -> bool:
    return EVAL_LOCK.exists() and EVAL_LOCK.read_text().strip() == eval_hash()


def cmd_check_eval(a):
    if eval_ok():
        print("eval OK")
    else:
        print("eval MISMATCH: agents/eval/ differs from agents/eval.lock", file=sys.stderr)
        sys.exit(1)


# ---------- results ----------

def results() -> list[dict]:
    out = []
    for f in sorted(EXPERIMENTS.glob("H-*/result.json")):
        out.append(json.loads(f.read_text()))
    return out


def best(lock: str | None = None) -> dict | None:
    ok = [r for r in results() if r.get("verdict") != "error" and r.get("score") is not None
          and (lock is None or r.get("eval_lock") == lock)]
    return max(ok, key=lambda r: r["score"]) if ok else None


def save_result(hid: str, score, verdict: str, metrics: dict, notes: str = "") -> dict:
    lock = EVAL_LOCK.read_text().strip() if EVAL_LOCK.exists() else None
    r = {"id": hid, "score": score, "verdict": verdict, "metrics": metrics, "notes": notes,
         "eval_lock": lock, "recorded_at": now()}
    d = EXPERIMENTS / hid
    d.mkdir(parents=True, exist_ok=True)
    (d / "result.json").write_text(json.dumps(r, indent=2) + "\n")
    return r


def cmd_evaluate(a):
    hyp_path(a.id)
    if not eval_ok():
        raise SystemExit("refusing to evaluate: agents/eval/ does not match agents/eval.lock")
    cand = EXPERIMENTS / a.id / "candidate"
    out = EXPERIMENTS / a.id / ("eval_output.json" if a.split == "dev" else "holdout_output.json")
    lock = EVAL_LOCK.read_text().strip()
    prev = best(lock)
    timeout = 60 * int(config()["budget"]["max_experiment_minutes"])
    try:
        venv_py = ROOT.parent / ".venv" / "bin" / "python"
        py = str(venv_py) if venv_py.exists() else sys.executable  # the judge needs the project env (uv sync)
        p = subprocess.run([py, str(EVAL_DIR / "run.py"), "--candidate", str(cand), "--out", str(out),
                            "--split", a.split], capture_output=True, text=True, timeout=timeout)
        code, log = p.returncode, (p.stdout + p.stderr)[-4000:]
    except subprocess.TimeoutExpired:
        code, log = -1, f"timeout after {timeout}s"
    if a.split != "dev":
        res = json.loads(out.read_text()) if code == 0 and out.exists() else {"error": log}
        res["eval_lock"], res["recorded_at"] = lock, now()
        (EXPERIMENTS / a.id / "holdout.json").write_text(json.dumps(res, indent=2) + "\n")
        print(json.dumps({k: res.get(k) for k in ("score", "error")}, indent=2))
        return
    if code != 0 or not out.exists():
        r = save_result(a.id, None, "error", {}, log)
    else:
        res = json.loads(out.read_text())
        score = float(res["score"])
        margin = float(config()["submission"]["min_improvement"])
        verdict = "improved" if prev is None or score > prev["score"] + margin else "no_gain"
        r = save_result(a.id, score, verdict, res.get("metrics", {}))
    print(json.dumps(r, indent=2))
    if prev:
        print(f"previous best: {prev['id']} score={prev['score']}")


def cmd_record(a):
    hyp_path(a.id)
    if a.verdict != "error":
        raise SystemExit("only --verdict error may be recorded by hand; scores come from `agentctl evaluate`")
    print(json.dumps(save_result(a.id, None, "error", {}, a.notes or ""), indent=2))


# ---------- status / budget ----------

def cmd_status(a):
    hyps = all_hyps()
    counts = {s: sum(1 for _, m in hyps if m["status"] == s) for s in STATUSES}
    lock = EVAL_LOCK.read_text().strip() if EVAL_LOCK.exists() else None
    rs = sorted([r for r in results() if r.get("score") is not None and r.get("eval_lock") == lock],
                key=lambda r: -r["score"])[:10]
    titles = {m["id"]: m["title"] for _, m in hyps}
    cfg = config()
    print(f"target: {cfg['target']['name'] or '(none)'} netuid={cfg['target']['netuid']}")
    print("backlog:", ", ".join(f"{k}={v}" for k, v in counts.items()))
    print("eval:", "OK" if eval_ok() else "MISMATCH or not locked")
    if rs:
        table = "| Rang | Hypothèse | Score | Verdict | Date |\n|---|---|---|---|---|\n" + "\n".join(
            f"| {i + 1} | {r['id']} {titles.get(r['id'], '')} | {r['score']:.6g} | {r['verdict']} | {r['recorded_at']} |"
            for i, r in enumerate(rs))
    else:
        table = "_Aucun résultat pour l'instant._"
    print(table)
    if a.write:
        s = STATE.read_text()
        s = re.sub(r"(<!-- agentctl:best:start -->\n).*?(\n<!-- agentctl:best:end -->)",
                   lambda m: m.group(1) + table + m.group(2), s, flags=re.S)
        STATE.write_text(s)
        print("STATE.md updated")


def cmd_budget(a):
    b = config()["budget"]
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    started_today = sum(1 for _, m in all_hyps() if m.get("claimed_at", "").startswith(today))
    running = sum(1 for _, m in all_hyps() if m["status"] == "claimed")
    left_day = b["max_experiments_per_day"] - started_today
    left_cycle = min(b["max_workers_per_cycle"], left_day)
    print(json.dumps({"started_today": started_today, "running": running,
                      "left_today": left_day, "may_start_now": max(left_cycle, 0)}))
    if left_cycle <= 0:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("new"); p.add_argument("title"); p.add_argument("--priority", type=int, default=3); p.add_argument("--body")
    p = sp.add_parser("list"); p.add_argument("--status", choices=STATUSES)
    p = sp.add_parser("claim"); p.add_argument("id"); p.add_argument("--by", required=True)
    p = sp.add_parser("close"); p.add_argument("id"); p.add_argument("--status", choices=("done", "abandoned"), required=True)
    p = sp.add_parser("evaluate"); p.add_argument("id"); p.add_argument("--split", choices=("dev", "holdout"), default="dev")
    p = sp.add_parser("record"); p.add_argument("id"); p.add_argument("--verdict", choices=VERDICTS, required=True); p.add_argument("--notes")
    p = sp.add_parser("status"); p.add_argument("--write", action="store_true")
    sp.add_parser("budget"); sp.add_parser("lock-eval"); sp.add_parser("check-eval")
    a = ap.parse_args()
    {"new": cmd_new, "list": cmd_list, "claim": cmd_claim, "close": cmd_close, "evaluate": cmd_evaluate,
     "record": cmd_record, "status": cmd_status, "budget": cmd_budget, "lock-eval": cmd_lock_eval,
     "check-eval": cmd_check_eval}[a.cmd](a)


if __name__ == "__main__":
    main()
