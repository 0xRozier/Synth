"""Diagnostic: does Deribit DVOL explain the error of our 1h variance forecast? (no lookahead: DVOL up to t-1min)"""
import sys, numpy as np, pandas as pd
from pathlib import Path
from synth_lib.benchmark.generate_predictions import load_minute_prices, load_module
ROOT = Path(__file__).resolve().parents[1]
m = load_module(ROOT / "agents/experiments/H-0017/candidate/modeling.py")
rows = []
for asset in ("BTC", "ETH"):
    dv = pd.read_parquet(ROOT / f"data/external/dvol_{asset}.parquet").set_index("time")["close"]
    f = load_minute_prices(ROOT / "data/market_data", asset, pd.Timestamp("2026-09-01", tz="UTC"), pd.Timestamp("2026-12-09", tz="UTC"))
    c = f["close"]
    for lo, hi in (("2026-10-06", "2026-11-03"), ("2026-11-27", "2026-12-08")):
        for t in pd.date_range(lo, hi, freq="2h", tz="UTC"):
            ctx = f.loc[t - pd.Timedelta(days=21): t - pd.Timedelta(minutes=1)]
            p = np.asarray(m.simulate(asset, t.isoformat(), 60, 3600, 400, context_prices=ctx)[2:], float)
            vm = np.var(np.log(p[:, -1] / p[:, 0]))
            fut = np.log(c.loc[t: t + pd.Timedelta(hours=1)]).diff().dropna()
            if len(fut) < 55: continue
            rv = float((fut ** 2).sum())
            d = dv.loc[:t - pd.Timedelta(minutes=1)]
            if len(d) < 300: continue
            iv = (d.iloc[-1] / 100) ** 2 / (365 * 24)
            past = np.log(c.loc[t - pd.Timedelta(hours=1): t - pd.Timedelta(minutes=1)]).diff().dropna()
            rows.append(dict(asset=asset, per=lo[:7], t=t, y=np.log(rv / vm), x_iv=np.log(iv / vm),
                             d15=np.log(d.iloc[-1] / d.iloc[-16]), d60=np.log(d.iloc[-1] / d.iloc[-61]),
                             d240=np.log(d.iloc[-1] / d.iloc[-241]), x_past=np.log(max((past ** 2).sum(), 1e-12) / vm)))
df = pd.DataFrame(rows)
df.to_parquet(ROOT / "data/work/dvol_diag.parquet")
import numpy.linalg as la
for per, g in df.groupby("per"):
    print(per, len(g), "mean y %.3f sd %.3f" % (g.y.mean(), g.y.std()))
    for cols in (["x_past"], ["x_iv"], ["d15", "d60", "d240"], ["x_past", "x_iv", "d60"]):
        X = np.column_stack([np.ones(len(g))] + [g[c] for c in cols]); b, *_ = la.lstsq(X, g.y, rcond=None)
        r2 = 1 - ((g.y - X @ b) ** 2).sum() / ((g.y - g.y.mean()) ** 2).sum()
        print("  ", cols, "R2 %.3f" % r2, "coef", np.round(b[1:], 3))
# out-of-sample: fit on Oct, apply to Dec
tr, te = df[df.per == "2026-10"], df[df.per == "2026-11"]
for cols in (["x_iv"], ["x_iv", "d60"], ["d15", "d60", "d240"]):
    X = np.column_stack([np.ones(len(tr))] + [tr[c] for c in cols]); b, *_ = la.lstsq(X, tr.y, rcond=None)
    Xt = np.column_stack([np.ones(len(te))] + [te[c] for c in cols])
    base = ((te.y - tr.y.mean()) ** 2).mean(); fit = ((te.y - Xt @ b) ** 2).mean()
    print("OOS", cols, "MSE reduction %.1f%%" % (100 * (1 - fit / base)))
