"""Research (experiment 4, hybrid): our paths, rescaled by a foundation model's view of the volatility level.

Base paths come from BASE (default H-0017's modeling.py). The foundation model (fm_paths.fm_quantiles)
forecasts per-step return quantiles; its robust per-step sd (from the 16-84% quantile range, so the
extrapolated tails do not count) gives a horizon variance V_fm. The base paths' own horizon variance is
V_ours. Every increment of the base paths is scaled by (V_fm / V_ours) ** (HYB_W / 2), clipped to
[HYB_LO, HYB_HI]: HYB_W = 0 is the base model, 1 trusts the foundation model's level entirely.

Env: BASE, HYB_W (0.5), HYB_LO (0.7), HYB_HI (1.4), and fm_paths' FM_MODEL, FM_CTX, FM_THREADS.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fm_paths  # noqa: E402


def _load(name, path):
    path = Path(path)
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


BASE = _load("hyb_base", os.environ.get("BASE", ROOT / "agents/experiments/H-0017/candidate/modeling.py"))
CONTEXT_DAYS = max(int(getattr(BASE, "CONTEXT_DAYS", 30)), fm_paths.CONTEXT_DAYS)
W = float(os.environ.get("HYB_W", "0.5"))
LO, HI = float(os.environ.get("HYB_LO", "0.7")), float(os.environ.get("HYB_HI", "1.4"))


def fm_horizon_var(context_prices, time_increment, steps):
    q, lev, _ = fm_paths.fm_quantiles(context_prices, time_increment, steps)
    i16, i84 = int(np.argmin(np.abs(lev - 0.16))), int(np.argmin(np.abs(lev - 0.84)))
    z = 0.994  # normal score of the 16/84% levels (0.16 -> -0.994)
    sd = (q[:, i84] - q[:, i16]) / (2 * z) / 1e4
    return float((sd ** 2).sum())


TARGET = os.environ.get("FM_TARGET", "returns")  # "logrv": forecast the hourly log realized variance
RV_CTX_H = int(os.environ.get("FM_RV_CTX_H", "720"))


def fm_horizon_var_logrv(context_prices, time_length):
    """Expected realized variance over the horizon from a forecast of the hourly log realized variance."""
    import torch
    c = fm_paths._closes(context_prices)
    r = np.log(c.resample("5min", label="right", closed="right").last().ffill()).diff().dropna()
    rv = (r ** 2).resample("1h", label="right", closed="right").sum()
    rv = rv[rv > 0].iloc[-RV_CTX_H:]
    x = np.log(rv.to_numpy())
    hours = max(1, int(np.ceil(time_length / 3600)))
    p = fm_paths._pipe()
    lev = fm_paths._levels(p)
    q, _ = p.predict_quantiles([torch.tensor(x, dtype=torch.float32)], prediction_length=hours, quantile_levels=lev)
    q = np.asarray(q[0], float).reshape(hours, len(lev))
    # E[exp(X)] from the quantile grid: average exp over the levels, weighted by their spacing
    w = np.gradient(np.asarray(lev))
    w = w / w.sum()
    e = (np.exp(q) * w).sum(axis=1)
    frac = time_length / 3600 / hours  # a 1h prompt uses one hour
    return float(e.sum() * frac)


def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    out = BASE.simulate(asset, start_time, time_increment, time_length, num_simulations, context_prices=context_prices)
    if W == 0:
        return out
    p = np.asarray(out[2:], float)
    steps = p.shape[1] - 1
    ctx = context_prices.loc[context_prices.index[-1] - pd.Timedelta(days=fm_paths.CONTEXT_DAYS):]
    if TARGET == "logrv":
        v_fm = fm_horizon_var_logrv(context_prices, time_length)
    else:
        v_fm = fm_horizon_var(ctx, time_increment, steps)
    inc = np.diff(np.log(p), axis=1)
    v_ours = float(np.var(inc.sum(axis=1)))
    if not (v_fm > 0 and v_ours > 0):
        return out
    s = float(np.clip((v_fm * float(os.environ.get("HYB_FMVAR", "1.0")) / v_ours) ** (W / 2), LO, HI))
    logp = np.log(p[:, :1]) + np.concatenate([np.zeros((p.shape[0], 1)), np.cumsum(inc * s, axis=1)], axis=1)
    return (out[0], out[1], *[r.tolist() for r in np.exp(logp)])
