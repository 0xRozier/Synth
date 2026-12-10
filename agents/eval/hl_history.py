"""Minute price history for Hyperliquid-routed assets (HYPE, commodities, tokenized equities).

The validator prices these on Hyperliquid, which serves only its last ~5000 one-minute candles
(~3.5 days). A backtest on a past window therefore cannot ask the venue for the context a miner
had. What survives is the validator's own record: the Synth API keeps, for every prompt it
scored, the realized path it scored against (/validation/realized-path). This module stitches
those paths back into the minute store the generator reads (market_data/prices/{asset}/1m):

  * HYPE: crypto-1h paths (1-minute steps, one prompt every few minutes), so the rebuilt
    history is a full minute grid of closes, as a live miner would see it.
  * com-equ assets: com-equ-24h paths (5-minute steps), so only one minute in five carries a
    close and the other four are NaN. A live miner has every minute; here the context is
    honestly coarser. A candidate must read these contexts at 5-minute resolution.

Only closes exist (open/high/low = close at the priced minutes, volume and trade_count NaN).
A point of a path started at t + k*increment is the validator's price at that minute, i.e. the
close of the bar stamped t + k*increment, the convention _slice_real_prices reads back.

No lookahead is introduced: the store only holds prices, and the generator slices each context
so that it ends before the prompt it serves, exactly as for Binance assets.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from synth.validator.competition_config import COM_EQU_24H, CRYPTO_1H
from synth_lib.backtester.config import slug_for
from synth_lib.backtester.field_store import read_days, scores_dir
from synth_lib.backtester.scripts.build_offline_bundle import build_bundle
from synth_lib.preparation.config import HYPERLIQUID_SYMBOLS, OHLCV_COLUMNS, default_store_root
from synth_lib.preparation.realized_path_store import RealizedPathStore, prefetch_realized_paths

SOURCE = "synth_realized_path"


def is_hyperliquid(asset: str) -> bool:
    return asset in HYPERLIQUID_SYMBOLS


def history_competition(asset: str):
    """The competition whose realized paths give the finest history for the asset."""
    return CRYPTO_1H if asset in CRYPTO_1H.asset_list else COM_EQU_24H


def _cover(starts: list[pd.Timestamp], begin: pd.Timestamp, end: pd.Timestamp, span: pd.Timedelta,
           overlap: pd.Timedelta) -> list[pd.Timestamp]:
    """A small subset of prompt starts whose paths [t, t + span] cover [begin, end]."""
    chosen, covered, i = [], begin, 0
    starts = sorted(s for s in starts if begin - span <= s <= end)
    while covered < end and i < len(starts):
        # latest start that still connects to what is covered; else jump the gap
        j = i
        while j + 1 < len(starts) and starts[j + 1] <= covered - overlap:
            j += 1
        pick = starts[j] if starts[j] <= covered else starts[i]
        chosen.append(pick)
        covered = max(covered, pick + span)
        i = j + 1
        while i < len(starts) and starts[i] <= pick:
            i += 1
    return chosen


def build_history(asset: str, begin: pd.Timestamp, end: pd.Timestamp, field_root: Path, log=print) -> dict:
    """Rebuild the minute store of a Hyperliquid asset over [begin, end) from realized paths."""
    comp = history_competition(asset)
    span = pd.Timedelta(seconds=comp.time_length)
    days = (end - begin).days + 2
    build_bundle(slug=slug_for(comp), days=days, eval_end=end.to_pydatetime(), assets=[asset],
                 out=field_root, realized_paths=False)
    scores = read_days(scores_dir(field_root, slug_for(comp), asset),
                       (begin - span).to_pydatetime(), end.to_pydatetime())
    approx = sorted(pd.to_datetime(scores["scored_time"], utc=True).unique() - span) if not scores.empty else []
    # the overlap absorbs the up-to-30-min snap from the approximate start to the exact one
    picks = _cover(list(approx), begin, end, span, overlap=min(span / 4, pd.Timedelta(minutes=45)))
    store = RealizedPathStore(asset, comp.time_length, comp.time_increment)
    mapping = prefetch_realized_paths(store, picks, verbose=False)

    step = pd.Timedelta(seconds=comp.time_increment)
    # Each path is used from its start up to the next chosen path's start, so the grid keeps one
    # phase per path (paths start at arbitrary minutes; interleaving two 5-minute grids would make
    # 2- and 3-minute steps). The tail of the last path is kept whole.
    points: dict[pd.Timestamp, float] = {}
    exacts = sorted(set(mapping.values()))
    for k, exact in enumerate(exacts):
        series = store.get(exact, tolerance_minutes=0)
        if series is None:
            continue
        stop = exacts[k + 1] if k + 1 < len(exacts) else series.index[-1] + step
        for ts, px in series.items():
            if ts < stop and np.isfinite(px):
                points[ts] = float(px)
    closes = pd.Series(points, dtype=float).sort_index()

    root = default_store_root(asset)
    root.mkdir(parents=True, exist_ok=True)
    stamp = pd.Timestamp.now(tz="UTC").floor("s")
    day, filled = begin.normalize(), {}
    while day < end:
        grid = pd.date_range(day, periods=24 * 60, freq="1min", tz="UTC")
        close = closes.reindex(grid)
        frame = pd.DataFrame({"timestamp": grid, "open": close.values, "high": close.values,
                              "low": close.values, "close": close.values,
                              "volume": np.nan, "trade_count": np.nan})
        frame = frame[["timestamp", *OHLCV_COLUMNS]]
        frame["source"] = SOURCE
        frame["ingested_at"] = stamp
        frame["is_final"] = True
        frame.to_parquet(root / f"date={day.date().isoformat()}.parquet", index=False)
        filled[day.date().isoformat()] = int(close.notna().sum())
        day += timedelta(days=1)
    per_day = 24 * 60 // (comp.time_increment // 60)
    short = {d: n for d, n in filled.items() if n < 0.95 * per_day}
    log(f"history {asset}: {len(picks)} paths asked, {len(set(mapping.values()))} found, "
        f"{len(filled)} days written at {step} resolution, {len(short)} days under 95% coverage")
    return {"asset": asset, "step_seconds": comp.time_increment, "days": len(filled), "short_days": short}
