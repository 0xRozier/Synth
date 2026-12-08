"""HAR volatility level, refitted on each prompt's own context (no lookahead), + param_vol simulation.

For the horizon H (minutes), on a grid of past times tau inside the context:
    y(tau) = log mean r^2 over (tau, tau+H]
    x(tau) = [log mean r^2 over the last w minutes for w in WINDOWS] + [weekend share of (tau, tau+H]]
OLS fit, prediction at the prompt time; the per-minute variance level is exp(yhat + s^2/2). The shape
along the horizon is param_vol's seasonal factor normalized to mean 1. Parameters via PARAMS (JSON),
on top of param_vol's.
"""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import param_vol as pv

H_DEFAULTS = dict(har_windows=[60, 240, 1440, 10080], har_grid=60, har_ridge=0.0, har_blend=1.0)
HP = {**H_DEFAULTS, **json.loads(os.environ.get("PARAMS", "{}"))}
CONTEXT_DAYS = pv.CONTEXT_DAYS


def _har_level(r2: np.ndarray, times: pd.DatetimeIndex, t0: pd.Timestamp, H: int, p: dict) -> float | None:
    n = len(r2)
    cs = np.concatenate([[0.0], np.cumsum(r2)])
    wins = p["har_windows"]
    wmax = max(wins)
    wk = np.asarray(times.dayofweek >= 5, dtype=float)
    cw = np.concatenate([[0.0], np.cumsum(wk)])
    idx = np.arange(wmax, n - H, p["har_grid"])  # tau = index of the last known minute
    if len(idx) < 30:
        return None
    eps = 1e-14

    def feats(i):
        f = [np.log((cs[i] - cs[i - w]) / w + eps) for w in wins]
        return f

    X = np.array([feats(i) for i in idx])
    wkf = (cw[idx + H] - cw[idx]) / H
    y = np.log((cs[idx + H] - cs[idx]) / H + eps)
    X = np.column_stack([np.ones(len(idx)), X, wkf])
    lam = p["har_ridge"]
    beta = np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y)
    resid = y - X @ beta
    s2 = resid.var()
    fut = pd.date_range(t0, periods=H, freq="1min")
    wk_now = float(np.mean(fut.dayofweek >= 5))
    x_now = np.array([1.0, *feats(n), wk_now])
    return float(np.exp(x_now @ beta + s2 / 2))


def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    p = {**pv.P, **HP, "_asset": asset}
    sd, last = pv.vol_profile(context_prices, start_time, time_increment, time_length, p)
    c = pv._closes(context_prices).dropna()
    r = np.log(c).diff().dropna()
    r = r[np.isfinite(r)]
    gap = np.maximum(r.index.to_series().diff().dt.total_seconds().fillna(60).to_numpy() / 60.0, 1.0)
    r2 = (r.to_numpy() ** 2) / gap
    t0 = pd.Timestamp(start_time)
    t0 = t0.tz_localize("UTC") if t0.tzinfo is None else t0
    lvl = _har_level(r2, r.index, t0, time_length // 60, p)
    if lvl is not None:
        n = time_increment // 60
        shape = sd ** 2 / np.mean(sd ** 2)
        target = lvl * n * p["scale"] ** 2 * shape
        b = p["har_blend"]
        sd = np.sqrt(b * target + (1 - b) * sd ** 2)
    orig = pv.vol_profile
    pv.vol_profile = lambda *a, **k: (sd, last)
    try:
        return pv.simulate(asset, start_time, time_increment, time_length, num_simulations, context_prices)
    finally:
        pv.vol_profile = orig
