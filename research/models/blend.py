"""Research: mixture of paths from H-0017 and the external argon champion (research/external).
BLEND_W = share of paths taken from argon. Argon gets the last 7 days of context (its default)."""
import importlib.util, os
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]

def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

OURS = _load("h17", ROOT / "agents/experiments/H-0017/candidate/modeling.py")
ARGON = _load("argon", ROOT / "research/external/argon_modeling.py")
CONTEXT_DAYS = 30
W = float(os.environ.get("BLEND_W", "0.5"))

def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    k = 2 * int(round(W * num_simulations / 2))  # even: argon builds antithetic pairs
    a = OURS.simulate(asset, start_time, time_increment, time_length, num_simulations - k, context_prices=context_prices)
    if k == 0:
        return a
    ctx = context_prices
    if hasattr(ctx, "index") and len(ctx):
        ctx = ctx.loc[ctx.index[-1] - pd.Timedelta(days=7):]
    b = ARGON.simulate(asset, start_time, time_increment, time_length, k, context_prices=ctx)  # each model draws its own full design
    pa, pb = np.asarray(a[2:], float), np.asarray(b[2:], float)
    pb = pb * (pa[0, 0] / pb[0, 0])  # same anchor price
    paths = np.vstack([pa, pb])
    return (start_time, time_increment, *[p.tolist() for p in paths])
