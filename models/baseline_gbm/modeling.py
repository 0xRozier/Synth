"""Baseline: log-normal martingale (GBM without drift), volatility = std of 1-minute log returns
over the context. Same model as synth-lib's benchmark starter, seeded for reproducibility.

Contract (synth-lib benchmark): simulate(...) -> (start_time, time_increment, *paths); each path has
time_length // time_increment + 1 points and starts at the context's last close.
"""
from __future__ import annotations

import hashlib
import os

import numpy as np

CONTEXT_DAYS = 7  # days of minute OHLCV history passed as context_prices (3..30)


def _rng(asset: str, start_time) -> np.random.Generator:
    seed = int(os.environ.get("SYNTH_BENCHMARK_SEED", "0"))
    key = int(hashlib.sha256(f"{asset}|{start_time}".encode()).hexdigest()[:8], 16)
    return np.random.default_rng([seed, key])


def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    steps = time_length // time_increment + 1
    closes = context_prices["close"].dropna()
    last = float(closes.iloc[-1])
    rets = np.diff(np.log(np.asarray(closes, dtype=float)))
    rets = rets[np.isfinite(rets)]
    sigma = float(np.std(rets)) * (time_increment / 60.0) ** 0.5 if rets.size > 10 else 1e-3
    shocks = _rng(asset, start_time).normal(0.0, sigma, size=(num_simulations, steps))
    shocks[:, 0] = 0.0
    paths = last * np.exp(np.cumsum(shocks, axis=1))
    return (start_time, time_increment, *[p.tolist() for p in paths])
