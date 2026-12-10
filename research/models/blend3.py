"""Research: H-0018 mixture (H-0017 + argon) plus a third external model. Env: ARGON_W, EXTRA (path to a
modeling.py), EXTRA_W, EXTRA_SERIES=1 if it expects a close Series. Each model draws its own full design."""
import importlib.util, os, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]

def _load(name, path):
    path = Path(path); sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

OURS = _load("h17", os.environ.get("OURS", ROOT / "agents/experiments/H-0017/candidate/modeling.py"))
ARGON = _load("argon", ROOT / "research/external/argon_modeling.py")
EXTRA = _load("extra", os.environ["EXTRA"]) if os.environ.get("EXTRA") else None
CONTEXT_DAYS = 30
AW, XW = float(os.environ.get("ARGON_W", "0.4")), float(os.environ.get("EXTRA_W", "0.0"))

def _ctx(c, days):
    return c.loc[c.index[-1] - pd.Timedelta(days=days):] if hasattr(c, "index") and len(c) else c

def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    ka = 2 * int(round(AW * num_simulations / 2)); kx = 2 * int(round(XW * num_simulations / 2)) if EXTRA else 0
    sets = [np.asarray(OURS.simulate(asset, start_time, time_increment, time_length, num_simulations - ka - kx, context_prices=context_prices)[2:], float)]
    if ka:
        sets.append(np.asarray(ARGON.simulate(asset, start_time, time_increment, time_length, ka, context_prices=_ctx(context_prices, 7))[2:], float))
    if kx:
        c = _ctx(context_prices, int(getattr(EXTRA, "CONTEXT_DAYS", 7)))
        if os.environ.get("EXTRA_SERIES"): c = c["close"]
        sets.append(np.asarray(EXTRA.simulate(asset, start_time, time_increment, time_length, kx, context_prices=c)[2:], float))
    p0 = sets[0][0, 0]
    paths = np.vstack([sets[0]] + [s * (p0 / s[:, :1]) for s in sets[1:]])
    return (start_time, time_increment, *[p.tolist() for p in paths])
