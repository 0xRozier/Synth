# H-0023 candidate (com-equ model with earnings bump). This line also keys the judge cache.
"""Candidate: H-0018 for crypto, plus a dedicated com-equ-24h model.

com-equ-24h assets (XAU, SP500, WTIOIL, NVDAX, GOOGLX, TSLAX, AAPLX, SPCX) go to equ_model.py (seasonal
profile on the New York clock, 5-minute context), mixed 30/70 with argon (crypto stays 60/40).
Crypto assets are unchanged from H-0018, described below.

H-0018: a mixture of paths from two independent models.

- 60% of the paths come from H-0017 (h17_model.py, this repository's model).
- 40% come from the public gemini-4-argon champion (argon_model.py; synthdataco/autoquant, campaign 6,
  MIT license, copied unchanged), which receives the last 7 days of context.

Each model draws its own full path design (antithetic pairs, stratified multipliers) for its share, so
neither subset is biased. Both paths sets start from the same last price.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

_HERE = Path(__file__).resolve().parent


def _load(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, _HERE / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_OURS = _load("h0018_h17_model", "h17_model.py")
_ARGON = _load("h0018_argon_model", "argon_model.py")
_EQU = _load("h0021_equ_model", "equ_model.py")
COM_EQU = {"XAU", "SP500", "WTIOIL", "NVDAX", "GOOGLX", "TSLAX", "AAPLX", "SPCX"}

CONTEXT_DAYS = 30
ARGON_SHARE = {86_400: 0.4, 3_600: 0.4}  # by time_length
ARGON_CONTEXT_DAYS = 7
EQU_ARGON_SHARE = 0.7  # com-equ-24h: per-asset grid 2026-10-10 -> 11-03, argon 0.7 better on 6 of 8 assets


def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    w = EQU_ARGON_SHARE if asset in COM_EQU else ARGON_SHARE.get(int(time_length), 0.4)
    k = 2 * int(round(w * num_simulations / 2))  # even: argon builds antithetic pairs
    k = min(k, num_simulations - 2) if num_simulations > 2 else 0
    own = _EQU if asset in COM_EQU else _OURS
    a = own.simulate(asset, start_time, time_increment, time_length, num_simulations - k, context_prices=context_prices)
    if k <= 0:
        return a
    ctx = context_prices
    if hasattr(ctx, "index") and isinstance(ctx.index, pd.DatetimeIndex) and len(ctx):
        ctx = ctx.loc[ctx.index[-1] - pd.Timedelta(days=ARGON_CONTEXT_DAYS):]
    b = _ARGON.simulate(asset, start_time, time_increment, time_length, k, context_prices=ctx)
    pa = np.asarray(a[2:], dtype=float)
    pb = np.asarray(b[2:], dtype=float)
    if not np.isfinite(pb).all() or pb.shape[1] != pa.shape[1] or pb[0, 0] <= 0:
        # fall back to our model alone for the full count
        return own.simulate(asset, start_time, time_increment, time_length, num_simulations, context_prices=context_prices)
    pb = pb * (pa[0, 0] / pb[:, :1])  # same anchor price for every path
    paths = np.vstack([pa, pb])
    return (start_time, time_increment, *[p.tolist() for p in paths])
