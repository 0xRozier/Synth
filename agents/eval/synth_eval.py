"""Faithful local replica of the synth-lib verdict, restricted to the assets we can backtest.

Pipeline for one split (a fixed historical window, see config.json):
  1. prepare(): minute prices (Binance via data-api.binance.vision) + offline bundle of the
     field's scores, and the start_times the validator actually scored in the window.
  2. generate(): runs the candidate's modeling.py through synth-lib's own no-lookahead
     generator (synth_lib/benchmark/generate_predictions.py) at exactly those start_times,
     with a one-horizon lead-in so the candidate is not classified as a late joiner.
  3. score(): per asset, synth_lib.backtest() injects the candidate (uid 999) into the archived
     field; per competition, compute_combined_smoothed_scores() replays the validator's
     aggregation; reward_metrics() sums the candidate's reward weights over the window.

Score = 100 x mean over competitions of min(1, candidate reward / best other miner's reward),
the synth-lib benchmark formula. Field and candidate are both aggregated over the same asset set
(config "assets", per competition), so excluding an asset does not penalize the candidate.

Hyperliquid-routed assets (HYPE, commodities, tokenized equities) have no venue history beyond
~3.5 days: their minute store is rebuilt from the validator's archived realized paths
(hl_history.py) and they are scored against those same paths (build_bundle realized_paths).

Everything heavy is cached under data/ (git-ignored); the cache is keyed by the split window, so
two runs on the same split share prices and field data.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]          # repo root
DATA = ROOT / "data"                                # cwd for synth-lib (it reads ./market_data)
CONFIG = json.loads((Path(__file__).parent / "config.json").read_text())
os.environ.setdefault("BINANCE_API_HOST", "https://data-api.binance.vision")  # api.binance.com is geo-blocked (451)
OFFLINE_ROOT = DATA / "offline_field"
OFFLINE_ENV = "SYNTH_BACKTESTER_OFFLINE_DATA_ROOT"  # set => synth-lib reads the bundle instead of the API
os.environ[OFFLINE_ENV] = str(OFFLINE_ROOT)
DATA.mkdir(exist_ok=True)
os.chdir(DATA)

from synth.validator.competition_config import COM_EQU_24H, CRYPTO_1H, CRYPTO_24H  # noqa: E402
from synth_lib.backtester.config import slug_for  # noqa: E402
from synth_lib.backtester.loading import get_miner_scores  # noqa: E402
from synth_lib.backtester.orchestration import backtest  # noqa: E402
from synth_lib.backtester.scoring import compute_combined_smoothed_scores  # noqa: E402
from synth_lib.backtester.scripts.build_offline_bundle import build_bundle  # noqa: E402
from synth_lib.preparation.event_calendar.events import CALENDAR_ENV, known_at, read_ledger  # noqa: E402
from synth_lib.benchmark.verdict.evaluate import (  # noqa: E402
    MINER_ID,
    asset_rank_stats,
    final_rank,
    reward_metrics,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hl_history import build_history, is_hyperliquid  # noqa: E402

COMPETITIONS = {slug_for(c): c for c in (CRYPTO_24H, CRYPTO_1H, COM_EQU_24H)}
CADENCE_MINUTES = {86_400: 60, 3_600: 20}  # scored density: hourly (24h), every 20 min (1h; 10 min before the 3-week dev of 2026-12-10)
GENERATOR = Path(sys.modules["synth_lib"].__file__).parent / "benchmark" / "generate_predictions.py"


def _ts(x: str) -> pd.Timestamp:
    return pd.Timestamp(x).tz_convert("UTC") if pd.Timestamp(x).tzinfo else pd.Timestamp(x, tz="UTC")


def split_window(split: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    s = CONFIG["splits"][split]
    return _ts(s["start"]), _ts(s["end"])


def competitions() -> list:
    return [COMPETITIONS[slug] for slug in CONFIG["competitions"]]


def assets_for(comp) -> list[str]:
    """The assets scored for a competition (config "assets" is keyed by competition slug)."""
    return list(CONFIG["assets"][slug_for(comp)])


def all_assets() -> list[str]:
    return sorted({a for comp in competitions() for a in assets_for(comp)})


def _setup_tag() -> str:
    """Prepared caches are keyed by the competition/asset set, so adding an asset re-prepares."""
    key = json.dumps({slug_for(c): assets_for(c) for c in competitions()}, sort_keys=True)
    return hashlib.sha256(key.encode()).hexdigest()[:8]


# ---------------------------------------------------------------- prepare

def prepare(split: str) -> dict[tuple[str, int], list[str]]:
    """Download prices and field data for a split; return the scored prompt start_times."""
    start, end = split_window(split)
    marker = DATA / f"prepared_{split}_{start:%Y%m%d}_{end:%Y%m%d}_{_setup_tag()}.json"
    if marker.exists():
        return {tuple(json.loads(k)): v for k, v in json.loads(marker.read_text()).items()}

    script = Path(sys.modules["synth_lib"].__file__).parent / "preparation" / "market_data.py"
    price_end = (end + timedelta(days=1)).strftime("%Y-%m-%d")
    days = (end - start).days + 2 + max(c.window_days for c in competitions())
    os.environ.pop(OFFLINE_ENV)  # the builders must hit the live API, not the (empty) bundle
    try:
        for asset in all_assets():
            if is_hyperliquid(asset):
                build_history(asset, _ts(CONFIG["price_history_start"]), _ts(price_end), DATA / "history_field")
            else:
                subprocess.run([sys.executable, str(script), "--asset", asset, "--start",
                                CONFIG["price_history_start"], "--end", price_end],
                               check=True, cwd=DATA, capture_output=True)
        for comp in competitions():
            binance = [a for a in assets_for(comp) if not is_hyperliquid(a)]
            venue = [a for a in assets_for(comp) if is_hyperliquid(a)]
            # Binance assets keep the local minute store as ground truth (as before); Hyperliquid
            # assets are scored against the validator's archived realized paths.
            for group, realized in ((binance, False), (venue, True)):
                if group:
                    build_bundle(slug=slug_for(comp), days=days, eval_end=end.to_pydatetime(),
                                 assets=group, out=OFFLINE_ROOT, realized_paths=realized)
    finally:
        os.environ[OFFLINE_ENV] = str(OFFLINE_ROOT)

    prompts: dict[tuple[str, int], list[str]] = {}
    for comp in competitions():
        gen_start = start - pd.Timedelta(seconds=comp.time_length)  # lead-in, see run_verdict.generation_start
        for asset in assets_for(comp):
            scores = get_miner_scores(
                (gen_start + pd.Timedelta(seconds=comp.time_length)).to_pydatetime(),
                end.to_pydatetime(), asset, comp.time_length, comp.time_increment)
            starts = [] if scores.empty else sorted(pd.to_datetime(scores["start_time"], utc=True).unique())
            prompts[(asset, comp.time_length)] = [t.isoformat() for t in starts if gen_start <= t < end]
    if not any(prompts.values()):
        raise RuntimeError(f"no field scores for split {split}: is the Synth API still publishing this window?")
    marker.write_text(json.dumps({json.dumps(list(k)): v for k, v in prompts.items()}))
    return prompts


# ---------------------------------------------------------------- generate

# Event calendar ledger (scheduled releases: CPI, NFP, FOMC, ...), versioned with the judge. Built by the
# human with agents/eval/build_calendar.py. A candidate reads the view through $SYNTH_BENCHMARK_CALENDAR,
# as in synth-lib's own verdict sandbox and serving miner.
CALENDAR_LEDGER = ROOT / "agents" / "eval" / "calendar" / "ledger.parquet"


def calendar_view(at: pd.Timestamp, out_dir: Path) -> Path | None:
    """The calendar as known at `at` (the first prompt's generation start): no date published later.

    Scheduled release dates are public weeks ahead, so one view frozen before the window covers it."""
    if not CALENDAR_LEDGER.exists():
        return None
    view = known_at(read_ledger(CALENDAR_LEDGER), at)
    path = out_dir / "calendar_events.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    view.to_parquet(path, index=False)
    return path


def generate(modeling: Path, split: str, prompts: dict, out_dir: Path, log) -> None:
    start, end = split_window(split)
    seed = int(CONFIG["seed"])
    env = {**os.environ, "SYNTH_BENCHMARK_SEED": str(seed), "PYTHONHASHSEED": str(seed % 2**32)}
    env.pop(CALENDAR_ENV, None)
    cal = calendar_view(start - pd.Timedelta(days=2), out_dir)
    if cal is not None:
        env[CALENDAR_ENV] = str(cal)
        log(f"calendar: {len(pd.read_parquet(cal))} events known at {start - pd.Timedelta(days=2)}")
    for comp in competitions():
        for asset in assets_for(comp):
            times = prompts[(asset, comp.time_length)]
            if not times:
                continue
            pt = out_dir / f"prompt_times_{asset}_{comp.time_length}.json"
            pt.parent.mkdir(parents=True, exist_ok=True)
            pt.write_text(json.dumps(times))
            cmd = [sys.executable, str(GENERATOR), "--modeling", str(modeling), "--asset", asset,
                   "--window-start", (start - pd.Timedelta(seconds=comp.time_length)).isoformat(),
                   "--window-end", end.isoformat(), "--data-root", str(DATA / "market_data"),
                   "--out-dir", str(out_dir / "predictions"),
                   "--cadence-minutes", str(CADENCE_MINUTES[comp.time_length]),
                   "--time-increment", str(comp.time_increment), "--time-length", str(comp.time_length),
                   "--num-simulations", str(CONFIG["num_simulations"]), "--prompt-times", str(pt)]
            p = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=DATA)
            log(f"generate {asset} {slug_for(comp)}: {len(times)} prompts, exit {p.returncode}")
            if p.returncode != 0:
                raise RuntimeError(f"generation failed for {asset} {slug_for(comp)}:\n{p.stderr[-3000:]}")


# ---------------------------------------------------------------- score

def score(name: str, split: str, predictions: Path, log) -> dict:
    start, end = split_window(split)
    window_days = (end - start).days
    per_comp, ratios = {}, []
    for comp in competitions():
        slug = slug_for(comp)
        results, per_asset = [], {}
        for asset in assets_for(comp):
            try:
                r = backtest(miner_name=name, asset=asset, time_length=comp.time_length,
                             time_increment=comp.time_increment, n_backtest_days=window_days,
                             predictions_dir=predictions, eval_end=end.to_pydatetime(), competition=comp,
                             match_tolerance_minutes=CADENCE_MINUTES[comp.time_length])
                results.append(r)
                per_asset[asset] = {"mean_crps": r.summary.get("mean_crps"),
                                    "num_prompts": r.summary.get("num_prompts"),
                                    **(asset_rank_stats(r.smoothed_scores) or {})}
            except Exception as exc:  # per-asset fault isolation, as in the verdict
                per_asset[asset] = {"error": repr(exc)[:500]}
        combined = compute_combined_smoothed_scores(results, competition=comp) if results else pd.DataFrame()
        entry = {"per_asset": per_asset, "assets_failed": [a for a, v in per_asset.items() if "error" in v]}
        if not combined.empty and (combined["miner_uid"] == MINER_ID).any():
            rank, field = final_rank(combined)
            entry.update(rank=rank, field_size=field, rewards=reward_metrics(combined),
                         rank_over_rounds=asset_rank_stats(combined))
            if entry["rewards"]:
                ratios.append(min(1.0, entry["rewards"]["reward_vs_top"]))
        else:
            ratios.append(0.0)
        per_comp[slug] = entry
        log(f"score {slug}: rank={entry.get('rank')}/{entry.get('field_size')} "
            f"vs_top={(entry.get('rewards') or {}).get('reward_vs_top')}")
    return {"score": round(100 * sum(ratios) / len(ratios), 3) if ratios else 0.0,
            "per_competition": per_comp}


def candidate_digest(candidate: Path) -> str:
    """Key of the prediction cache: every file of the candidate (not only modeling.py, which may load
    sibling modules) and the calendar ledger the candidate reads. Bytecode caches are left out."""
    h = hashlib.sha256()
    candidate = candidate.resolve()
    files = sorted(f for f in candidate.rglob("*") if f.is_file() and "__pycache__" not in f.parts)
    for f in files:
        h.update(f.relative_to(candidate).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    if CALENDAR_LEDGER.exists():
        h.update(b"calendar\0" + CALENDAR_LEDGER.read_bytes())
    return h.hexdigest()[:12]


def evaluate(candidate: Path, split: str, work: Path, log=print) -> dict:
    modeling = candidate / "modeling.py"
    if not modeling.exists():
        raise FileNotFoundError(f"{modeling} missing: a candidate is a directory with modeling.py exposing simulate()")
    prompts = prepare(split)
    name = f"cand_{candidate_digest(candidate)}_{split}"
    out = work / name
    generate(modeling.resolve(), split, prompts, out, log)
    result = score(name, split, out / "predictions", log)
    result["split"] = split
    result["window"] = [str(x) for x in split_window(split)]
    return result
