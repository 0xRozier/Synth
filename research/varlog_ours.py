"""Same metric as the Kaggle notebook (var_log_bias / var_log_sd, October 2026 random windows) for our model H-0017.
Forecast per-step sd = (q90 - q10) / 2.563 of our paths' per-step returns; realized = sum of squared returns (bp)."""
import sys, numpy as np, pandas as pd
from pathlib import Path
from synth_lib.benchmark.generate_predictions import load_minute_prices, load_module
ROOT = Path(__file__).resolve().parents[1]
m = load_module(ROOT / "agents/experiments/H-0017/candidate/modeling.py")
comp = sys.argv[1] if len(sys.argv) > 1 else "1h"
inc, tl = (60, 3600) if comp == "1h" else (300, 86400)
n = int(sys.argv[2]) if len(sys.argv) > 2 else 200
rng = np.random.default_rng(0)
out = []
for asset in ("BTC", "ETH", "SOL", "XRP"):
    f = load_minute_prices(ROOT / "data/market_data", asset, pd.Timestamp("2026-09-01", tz="UTC"), pd.Timestamp("2026-11-02", tz="UTC"))
    c = f["close"]
    for _ in range(n // 4):
        t = pd.Timestamp("2026-10-01", tz="UTC") + pd.Timedelta(minutes=int(rng.integers(0, 30 * 1440 - tl // 60)))
        t = t.floor(f"{inc // 60}min")
        ctx = f.loc[t - pd.Timedelta(days=30): t - pd.Timedelta(minutes=1)]
        p = np.asarray(m.simulate(asset, t.isoformat(), inc, tl, 1000, context_prices=ctx)[2:], float)
        r = np.diff(np.log(p), axis=1) * 1e4
        sd = (np.quantile(r, 0.9, axis=0) - np.quantile(r, 0.1, axis=0)) / 2.563
        fut = c.loc[t: t + pd.Timedelta(seconds=tl)].iloc[:: inc // 60]
        y = np.diff(np.log(fut.to_numpy())) * 1e4
        if len(y) < 0.9 * len(sd): continue
        out.append(np.log(max((y ** 2).sum(), 1e-9) / max((sd[: len(y)] ** 2).sum(), 1e-9)))
v = np.array(out)
print(comp, len(v), "var_log_bias %.3f var_log_sd %.3f" % (v.mean(), v.std()))
