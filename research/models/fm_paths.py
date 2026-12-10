"""Research (experiment 1, zero-shot): price paths from a pretrained time-series foundation model.

The model reads the last FM_CTX log returns (in basis points) at the prompt's step (5 min for 24h, 1 min
for 1h) and forecasts per-step quantiles of the next returns. Each path draws every step independently
from the per-step quantile function (interpolated in normal-score space, linear extrapolation beyond the
outer levels). No calibration, no temporal dependence: the raw model.

Env: FM_MODEL (default amazon/chronos-3-small), FM_CTX (default 2048), FM_SCALE (default 1.0, multiplies
the returns' spread around the median), FM_THREADS (default 2).
"""
from __future__ import annotations

import hashlib
import os
from statistics import NormalDist

import numpy as np
import pandas as pd

CONTEXT_DAYS = 8
MODEL = os.environ.get("FM_MODEL", "amazon/chronos-3-small")
CTX = int(os.environ.get("FM_CTX", "2048"))
SCALE = float(os.environ.get("FM_SCALE", "1.0"))
CENTER = os.environ.get("FM_CENTER", "")  # "mean": each step's draws recentred on mean 0
DRIFT = float(os.environ.get("FM_DRIFT", "1.0"))  # multiplier of the per-step median (0 = no drift)
_PIPE = None
_ND = NormalDist()


def _pipe():
    global _PIPE
    if _PIPE is None:
        import torch
        torch.set_num_threads(int(os.environ.get("FM_THREADS", "2")))
        from chronos import BaseChronosPipeline
        _PIPE = (_SimonsPipe(MODEL) if MODEL.startswith("abel-lab/")
                 else BaseChronosPipeline.from_pretrained(MODEL, device_map="cpu", dtype=torch.float32))
    return _PIPE


class _SimonsPipe:
    """Adapter: Simons-297M behind the small part of the Chronos pipeline interface used here."""

    def __init__(self, name):
        from simons import QUANTILES, Simons
        self.model = Simons.from_pretrained(name, device="cpu")
        self.quantiles = [float(x) for x in QUANTILES]

    def predict_quantiles(self, inputs, prediction_length, quantile_levels=None):
        from simons import forecast_series
        out = forecast_series(self.model, [np.asarray(x, dtype=np.float32) for x in inputs], prediction_length)
        return [np.asarray(o, float)[None] for o in out], None


def _levels(p):
    q = getattr(p, "quantiles", None)
    return list(q) if q is not None else list(p.model.chronos_config.quantiles)


def _closes(context_prices) -> pd.Series:
    c = context_prices["close"] if isinstance(context_prices, pd.DataFrame) else context_prices
    c = pd.to_numeric(c, errors="coerce").astype(float)
    return c.ffill().dropna()


def fm_quantiles(context_prices, time_increment, steps):
    """Per-step return quantiles (bp), shape (steps, n_levels), the levels, and the last price."""
    c = _closes(context_prices)
    n = time_increment // 60
    cs = c.resample(f"{n}min", label="right", closed="right").last().ffill() if n > 1 else c
    r = (np.log(cs).diff().dropna().to_numpy() * 1e4)[-CTX:]
    import torch
    p = _pipe()
    lev = _levels(p)
    q, _ = p.predict_quantiles([torch.tensor(r, dtype=torch.float32)], prediction_length=steps, quantile_levels=lev)
    q = np.asarray(q[0], float).reshape(steps, len(lev))
    q = np.sort(q, axis=1)
    return q, np.asarray(lev), float(c.iloc[-1])


def draw(q, lev, u):
    """Inverse quantile function per step at uniforms u (paths, steps), in normal-score space."""
    z = np.array([_ND.inv_cdf(x) for x in lev])
    zu = np.vectorize(_ND.inv_cdf)(np.clip(u, 1e-6, 1 - 1e-6))
    out = np.empty_like(u)
    for j in range(q.shape[0]):
        qj = q[j]
        v = np.interp(zu[:, j], z, qj)
        lo, hi = zu[:, j] < z[0], zu[:, j] > z[-1]
        s_lo = (qj[1] - qj[0]) / (z[1] - z[0])
        s_hi = (qj[-1] - qj[-2]) / (z[-1] - z[-2])
        v[lo] = qj[0] + (zu[lo, j] - z[0]) * s_lo
        v[hi] = qj[-1] + (zu[hi, j] - z[-1]) * s_hi
        out[:, j] = v
    return out


def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    steps = time_length // time_increment
    q, lev, last = fm_quantiles(context_prices, time_increment, steps)
    med = q[:, [len(lev) // 2]]
    q = DRIFT * med + SCALE * (q - med)
    seed = int.from_bytes(hashlib.sha256(f"{asset}|{start_time}|fm".encode()).digest()[:8], "little")
    rng = np.random.default_rng(seed)
    half = num_simulations // 2
    u = rng.random((half, steps))
    u = np.vstack([u, 1 - u])  # antithetic
    if u.shape[0] < num_simulations:
        u = np.vstack([u, rng.random((1, steps))])
    r = draw(q, lev, u) / 1e4
    if CENTER == "mean":
        r = r - r.mean(axis=0, keepdims=True)
    logp = np.concatenate([np.zeros((num_simulations, 1)), np.cumsum(r, axis=1)], axis=1)
    paths = last * np.exp(logp)
    return (start_time, time_increment, *[row.tolist() for row in paths])
