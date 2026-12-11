"""Fast research loop: score a modeling.py against the real field, prompt by prompt, in-process.

NOT the judge. Use it to iterate on a TRAIN window (default 2026-11-04 → 2026-11-17, before dev);
the official score comes from `agentctl evaluate` only.

It reuses synth-lib's no-lookahead context slicing and the validator's CRPS and prompt-score
functions, then approximates the leaderboard by each miner's mean prompt score over the sampled
prompts (the validator ranks a moving average of the same quantity).

    .venv/bin/python research/quick_eval.py models/baseline_gbm/modeling.py --comp 1h --every 6
"""
from __future__ import annotations

import argparse
import contextlib
import os
import io
import logging
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

from synth.validator.competition_config import COM_EQU_24H, CRYPTO_1H, CRYPTO_24H  # noqa: E402
from synth_lib.backtester.config import slug_for  # noqa: E402
from synth_lib.preparation.config import HYPERLIQUID_SYMBOLS  # noqa: E402
from synth_lib.preparation.realized_path_store import RealizedPathStore, prefetch_realized_paths  # noqa: E402
from synth.validator.crps_calculation import calculate_crps_for_miner, calculate_total_score_for_miner  # noqa: E402
from synth.validator.reward import compute_prompt_scores  # noqa: E402
from synth_lib.benchmark.generate_predictions import context_days_of, context_slice, load_minute_prices, load_module  # noqa: E402

COMPS = {"1h": CRYPTO_1H, "24h": CRYPTO_24H, "equ": COM_EQU_24H}
logging.disable(logging.WARNING)


def field_scores(comp, asset: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    slug = slug_for(comp)
    frames = []
    for base in ("offline_field", "research_field", "history_field"):
        root = DATA / base / "miner_scores" / slug / asset
        for f in sorted(root.glob("*.parquet")):
            d = pd.read_parquet(f)
            if {"miner_uid", "crps"} <= set(d.columns):
                if "start_time" not in d.columns:
                    d["start_time"] = pd.to_datetime(d["scored_time"], utc=True) - pd.Timedelta(seconds=comp.time_length)
                frames.append(d[["miner_uid", "crps", "start_time"]])
    df = pd.concat(frames).drop_duplicates(["miner_uid", "start_time"])
    df["start_time"] = pd.to_datetime(df["start_time"], utc=True)
    return df[(df.start_time >= start) & (df.start_time < end)]


def _rstore(asset, comp):
    return RealizedPathStore(asset, comp.time_length, comp.time_increment,
                             root=DATA / "market_data" / "realized" / asset / f"{comp.time_length}_{comp.time_increment}")


_W: dict = {}
_DAY_VIEWS: dict = {}


def _init(model_path: str, asset: str, comp_key: str, lo: str, hi: str, day_views: dict | None = None):
    comp = COMPS[comp_key]
    mod = load_module(Path(model_path))
    days = context_days_of(mod)
    frame = load_minute_prices(DATA / "market_data", asset, pd.Timestamp(lo) - pd.Timedelta(days=days + 1),
                               pd.Timestamp(hi) + pd.Timedelta(days=2))
    frame = frame.set_index("timestamp") if "timestamp" in frame.columns else frame
    _W.update(mod=mod, days=days, frame=frame, comp=comp, asset=asset, cross={}, day_views=day_views or {},
              realized=_rstore(asset, comp) if asset in HYPERLIQUID_SYMBOLS else None)
    # RESEARCH ONLY (XASSET=A,B,...): give the model the other assets' context, cut at the same instant
    # by the same context_slice. The judge's contract passes only the requested asset's prices.
    for other in [a for a in os.environ.get("XASSET", "").split(",") if a and a != asset]:
        f = load_minute_prices(DATA / "market_data", other, pd.Timestamp(lo) - pd.Timedelta(days=days + 1),
                               pd.Timestamp(hi) + pd.Timedelta(days=2))
        _W["cross"][other] = f.set_index("timestamp") if "timestamp" in f.columns else f


def _score_one(t: pd.Timestamp) -> tuple[pd.Timestamp, float]:
    comp, frame = _W["comp"], _W["frame"]
    ctx = context_slice(frame, t, comp.time_length, _W["days"])
    if _W.get("day_views") and t.strftime("%Y-%m-%d") in _W["day_views"]:
        os.environ["SYNTH_BENCHMARK_CALENDAR"] = _W["day_views"][t.strftime("%Y-%m-%d")]
    if _W["cross"]:
        _W["mod"].CROSS = {a: context_slice(f, t, comp.time_length, _W["days"]) for a, f in _W["cross"].items()}
    out = _W["mod"].simulate(_W["asset"], t.isoformat(), comp.time_increment, comp.time_length, 1000, context_prices=ctx)
    paths = np.asarray(out[2:], dtype="float32").astype(float)
    step = comp.time_increment // 60
    if _W.get("realized") is not None:  # Hyperliquid assets: the validator's archived realized path
        rp = _W["realized"].get(t)
        real = rp.to_numpy(float) if rp is not None else np.array([])
    if len(real) == 0 and NOFIELD:  # no archived realized path (after 2026-11-27): minute closes
        real = pd.to_numeric(frame["close"].loc[t: t + pd.Timedelta(seconds=comp.time_length): step], errors="coerce").to_numpy(float)
    elif _W.get("realized") is None:
        real = pd.to_numeric(frame["close"].loc[t: t + pd.Timedelta(seconds=comp.time_length): step], errors="coerce").to_numpy(float)
    if not np.isfinite(paths).all() or len(real) != paths.shape[1]:
        return t, -1.0
    if os.environ.get("ANCHOR_ORACLE") and np.isfinite(real[0]):  # DIAGNOSTIC ONLY (lookahead): true start price
        paths = paths * (real[0] / paths[:, :1])
    if comp.vol_scoring_blocks:
        crps, _ = calculate_total_score_for_miner(paths, real, comp.time_increment, comp.scoring_intervals, comp.vol_scoring_blocks)
    else:
        crps, _ = calculate_crps_for_miner(paths, real, comp.time_increment, comp.scoring_intervals)
    return t, float(crps)


NOFIELD = bool(os.environ.get("NOFIELD"))


def evaluate(model: str, comp_key: str, assets: list[str], start: str, end: str, every: int, workers: int, dump: str | None = None) -> dict:
    comp = COMPS[comp_key]
    lo, hi = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
    # same calendar contract as the judge: the view known 2 days before the window
    sys.path.insert(0, str(ROOT / "agents" / "eval"))
    import os as _os
    from synth_lib.preparation.event_calendar.events import CALENDAR_ENV, known_at, read_ledger
    ledger = ROOT / "agents/eval/calendar/ledger.parquet"
    if ledger.exists():
        view_path = DATA / "work" / f"calendar_{start}.parquet"
        view_path.parent.mkdir(parents=True, exist_ok=True)
        known_at(read_ledger(ledger), lo - pd.Timedelta(days=2)).to_parquet(view_path, index=False)
        _os.environ[CALENDAR_ENV] = str(view_path)
        # one view per prompt day, known 2 days before that day (a 6-week window with a single view
        # would hide every event whose as_of falls inside the window; the judge's windows are 1 week)
        led = read_ledger(ledger)
        for day in pd.date_range(lo.normalize(), hi.normalize(), freq="1D"):
            vp = DATA / "work" / f"calendar_day_{day:%Y-%m-%d}.parquet"
            known_at(led, day - pd.Timedelta(days=2)).to_parquet(vp, index=False)
            _DAY_VIEWS[day.strftime("%Y-%m-%d")] = str(vp)
    report = {}
    all_ours, all_field, dumps, all_rr = [], [], [], []
    if NOFIELD:
        # no field scores after 2026-11-27: score our own CRPS on a regular prompt grid, to compare variants
        # with each other (ALL = geometric mean over assets of the mean raw CRPS; only ratios between runs matter)
        cad = {86400: 60, 3600: 20}[comp.time_length] * every
        grid = list(pd.date_range(lo, hi - pd.Timedelta(seconds=comp.time_length), freq=f"{cad}min"))
        for asset in assets:
            with ProcessPoolExecutor(workers, initializer=_init, initargs=(model, asset, comp_key, str(lo), str(hi), dict(_DAY_VIEWS))) as ex:
                ours = dict(ex.map(_score_one, grid, chunksize=4))
            v = np.array([x for x in ours.values() if x >= 0])
            report[asset] = {"prompts": len(v), "failed": int(sum(x < 0 for x in ours.values())), "mean_crps": round(float(v.mean()), 4)}
            if dump:
                dumps.append(pd.DataFrame({"t": list(ours), "our_crps": list(ours.values()), "asset": asset}))
        if dump:
            pd.concat(dumps).to_parquet(dump)
        report["ALL"] = {"geo_mean_crps": round(float(np.exp(np.mean([np.log(r["mean_crps"]) for r in report.values()]))), 4)}
        return report
    for asset in assets:
        fs = field_scores(comp, asset, lo, hi)
        times = sorted(fs.start_time.unique())[::every]
        if asset in HYPERLIQUID_SYMBOLS:
            try:  # API down: rely on the paths already cached on disk
                with contextlib.redirect_stdout(io.StringIO()):
                    prefetch_realized_paths(_rstore(asset, comp), times, verbose=False)
            except Exception as e:  # noqa: BLE001
                print(f"[warn] prefetch {asset}: {e}", file=sys.stderr)
        with ProcessPoolExecutor(workers, initializer=_init, initargs=(model, asset, comp_key, str(lo), str(hi), dict(_DAY_VIEWS))) as ex:
            ours = dict(ex.map(_score_one, times, chunksize=4))
        rows = []
        for t in times:
            f = fs[fs.start_time == t]
            vals = np.concatenate([f.crps.to_numpy(float), [ours[t]]])
            with contextlib.redirect_stdout(io.StringIO()):
                ps = compute_prompt_scores(vals)[0]
            if ps is None:
                continue
            rows.append(pd.DataFrame({"miner_uid": list(f.miner_uid) + [999], "score": ps, "t": t}))
        df = pd.concat(rows)
        if dump:
            g = df[df.miner_uid != 999].groupby("t").score
            per = pd.DataFrame({"ours": df[df.miner_uid == 999].set_index("t").score,
                                "field_med": g.median(), "field_min": g.min(), "field_q10": g.quantile(0.1)})
            per["our_crps"] = pd.Series(ours)
            per["asset"] = asset
            dumps.append(per.reset_index(names="t"))
        # mean rank per round (1 = best), as the judge's rank_over_rounds
        rr = df.groupby("t").score.rank(method="min")[df.miner_uid == 999]
        all_rr.append(rr.to_numpy())
        means = df.groupby("miner_uid").score.mean()
        mine = means.pop(999)
        our_crps = np.array([v for v in ours.values() if v >= 0])
        field_med = fs[fs.crps >= 0].groupby("start_time").crps.median().reindex(times).to_numpy()
        report[asset] = {
            "prompts": len(times),
            "mean_score": round(mine, 2),
            "field_best": round(means.min(), 2), "field_median": round(means.median(), 2),
            "rank": int((means < mine).sum()) + 1, "field": len(means) + 1,
            "round_rank": round(float(rr.mean()), 1),
            "crps_vs_field_median": round(float(np.nanmean(our_crps / field_med[: len(our_crps)])), 4),
        }
        all_ours.append(mine)
        all_field.append(means)
    if dump:
        pd.concat(dumps).to_parquet(dump)
    tot = pd.concat(all_field, axis=1).mean(axis=1)
    m = float(np.mean(all_ours))
    report["ALL"] = {"mean_score": round(m, 2), "rank": int((tot < m).sum()) + 1, "field": len(tot) + 1,
                     "field_best": round(tot.min(), 2), "field_median": round(tot.median(), 2),
                     "round_rank": round(float(np.concatenate(all_rr).mean()), 1)}
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--comp", choices=list(COMPS), default="24h")  # equ = com-equ-24h
    ap.add_argument("--assets", default="BTC,ETH,SOL,XRP")
    ap.add_argument("--start", default="2026-11-04")
    ap.add_argument("--end", default="2026-11-03")  # dev starts 2026-11-03: research stops there
    ap.add_argument("--every", type=int, default=1, help="keep one prompt in N")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dump", help="write per-prompt scores to this parquet")
    a = ap.parse_args()
    t0 = time.time()
    rep = evaluate(a.model, a.comp, a.assets.split(","), a.start, a.end, a.every, a.workers, a.dump)
    for k, v in rep.items():
        print(f"{a.comp:>3} {k:>4} {v}")
    print(f"({time.time() - t0:.0f}s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
