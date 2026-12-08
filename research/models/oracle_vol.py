"""RESEARCH DIAGNOSTIC ONLY — LOOKS AHEAD. Never a candidate.

Uses the realized 1-minute volatility of the scored window itself (read from the local store) to
bound how much a perfect volatility forecast could gain. Same simulation as param_vol otherwise.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

import param_vol as pv  # noqa: E402  (research/models on sys.path via load_module)
from synth_lib.benchmark.generate_predictions import load_minute_prices

CONTEXT_DAYS = pv.CONTEXT_DAYS
MODE = os.environ.get("ORACLE", "level")  # level: realized std; profile: realized std per 15 min block
_cache: dict = {}


def _future(asset, t0, minutes):
    if asset not in _cache:
        _cache[asset] = load_minute_prices(Path(__file__).resolve().parents[2] / "data" / "market_data", asset,
                                           pd.Timestamp("2026-10-20", tz="UTC"), pd.Timestamp("2026-11-28", tz="UTC"))
    return _cache[asset]["close"].loc[t0: t0 + pd.Timedelta(minutes=minutes)]


def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    sd, last = pv.vol_profile(context_prices, start_time, time_increment, time_length)
    t0 = pd.Timestamp(start_time)
    fut = _future(asset, t0, time_length // 60)
    r = np.log(fut.astype(float)).diff().dropna().to_numpy()
    n = time_increment // 60
    if MODE == "level":
        sd = np.full_like(sd, np.std(r) * np.sqrt(n) * pv.P["scale"])
    _orig = pv.vol_profile
    pv.vol_profile = lambda *a, **k: (sd, last)
    try:
        return pv.simulate(asset, start_time, time_increment, time_length, num_simulations, context_prices)
    finally:
        pv.vol_profile = _orig
