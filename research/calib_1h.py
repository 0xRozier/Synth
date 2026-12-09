"""Diagnostic for crypto-1h: what in the context (no lookahead) predicts log(realized var / forecast var)?
Usage: PARAMS='{...}' python research/calib_1h.py START END FREQ"""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "models"))
from synth_lib.benchmark.generate_predictions import context_slice, load_minute_prices
import param_vol as M
lo, hi, fr = pd.Timestamp(sys.argv[1], tz="UTC"), pd.Timestamp(sys.argv[2], tz="UTC"), sys.argv[3]
rows = []
for a in ["BTC", "ETH", "SOL", "XRP"]:
    f = load_minute_prices(ROOT / "data/market_data", a, lo - pd.Timedelta(days=25), hi + pd.Timedelta(days=1))
    f = f.set_index("timestamp") if "timestamp" in f.columns else f
    close = pd.to_numeric(f.close, errors="coerce")
    for t in pd.date_range(lo, hi, freq=fr):
        ctx = context_slice(f, t, 3600, M.CONTEXT_DAYS)
        sd, last = M.vol_profile(ctx, t.isoformat(), 60, 3600, {**M.P, "_asset": a})
        fut = np.log(close.loc[t: t + pd.Timedelta(hours=1)].to_numpy(float))
        if len(fut) != 61 or not np.isfinite(fut).all(): continue
        c = ctx.apply(pd.to_numeric, errors="coerce").dropna(subset=["close"])
        r = np.log(c.close).diff()
        tc = c["trade_count"].astype(float) if "trade_count" in c else c["volume"].astype(float)
        vol = c["volume"].astype(float) * c.close
        mod = c.index.hour * 60 + c.index.minute
        # seasonal norms of activity: same minute-of-day bucket (hour) over the context
        h = c.index.hour
        tc_norm = tc.groupby(h).transform("median")
        rng = np.log(c.high / c.low)
        feat = dict(
            tc15=np.log(tc.iloc[-15:].mean() / tc_norm.iloc[-15:].mean()),
            tc60=np.log(tc.iloc[-60:].mean() / tc_norm.iloc[-60:].mean()),
            tc240=np.log(tc.iloc[-240:].mean() / tc_norm.iloc[-240:].mean()),
            v15_240=np.log(vol.iloc[-15:].mean() / vol.iloc[-240:].mean()),
            r15=np.log((r.iloc[-15:] ** 2).mean() / max(sd[0] ** 2, 1e-16)),
            r5=np.log((r.iloc[-5:] ** 2).mean() + 1e-16) - np.log(max(sd[0] ** 2, 1e-16)),
            rng15=np.log((rng.iloc[-15:] ** 2).mean() / (rng.iloc[-1440:] ** 2).mean()),
            ret60=abs(r.iloc[-60:].sum()) / np.sqrt((r.iloc[-1440:] ** 2).mean() * 60),
            mins=float(t.minute), hour=float(t.hour),
        )
        rows.append(dict(asset=a, t=t, lr=np.log(np.sum(np.diff(fut) ** 2) / np.sum(sd ** 2)), **feat))
d = pd.DataFrame(rows).replace([np.inf, -np.inf], np.nan).dropna()
print("n", len(d), "mean lr %.3f std %.3f" % (d.lr.mean(), d.lr.std()))
cols = ["tc15", "tc60", "tc240", "v15_240", "r15", "r5", "rng15", "ret60"]
for c in cols: print("%-8s corr %.3f" % (c, d[c].corr(d.lr)))
X = np.column_stack([np.ones(len(d))] + [d[c] for c in cols]); b = np.linalg.lstsq(X, d.lr, rcond=None)[0]
res = d.lr - X @ b; print("OLS", dict(zip(["const"] + cols, b.round(3))), "R2 %.3f" % (1 - res.var() / d.lr.var()))
d.to_parquet(ROOT / "data/work/calib_1h.parquet")
