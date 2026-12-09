"""Diagnostic: forecast vs realized 24h variance per prompt (no lookahead in the forecast).
Usage: PARAMS='{...}' python research/calib_24h.py START END"""
import os, sys, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "models"))
from synth_lib.benchmark.generate_predictions import context_slice, load_minute_prices
from synth_lib.preparation.event_calendar.events import CALENDAR_ENV, known_at, read_ledger
import param_vol as M
lo, hi = pd.Timestamp(sys.argv[1], tz="UTC"), pd.Timestamp(sys.argv[2], tz="UTC")
vp = ROOT / "data/work/calendar_calib.parquet"
known_at(read_ledger(ROOT / "agents/eval/calendar/ledger.parquet"), lo - pd.Timedelta(days=2)).to_parquet(vp, index=False)
os.environ[CALENDAR_ENV] = str(vp)
rows = []
for a in ["BTC", "ETH", "SOL", "XRP"]:
    f = load_minute_prices(ROOT / "data/market_data", a, lo - pd.Timedelta(days=32), hi + pd.Timedelta(days=2))
    f = f.set_index("timestamp") if "timestamp" in f.columns else f
    close = pd.to_numeric(f.close, errors="coerce")
    for t in pd.date_range(lo, hi, freq="3h"):
        ctx = context_slice(f, t, 86400, M.CONTEXT_DAYS)
        sd, last = M.vol_profile(ctx, t.isoformat(), 300, 86400, {**M.P, "_asset": a})
        fut = close.loc[t: t + pd.Timedelta(days=1)]
        r5 = np.log(fut.iloc[::5]).diff().dropna().to_numpy()
        if len(r5) < 280: continue
        cc = np.log(pd.to_numeric(ctx["close"], errors="coerce").dropna()).diff().dropna()
        x2 = (cc ** 2).to_numpy()
        nd = len(x2) // 1440  # daily realized variances, windows ending at the context end
        dv = pd.Series([x2[len(x2) - (i + 1) * 1440: len(x2) - i * 1440].sum() for i in range(nd)][::-1])
        dv = dv[dv > 0]
        feat = dict(ratio=np.log(M.STATE["ratio"]), d1_7=np.log(dv.iloc[-1] / dv.iloc[-7:].mean()),
                    l7_30=np.log(dv.iloc[-7:].mean() / dv.iloc[-30:].mean()), mx7=np.log(dv.iloc[-7:].max() / dv.iloc[-7:].median()),
                    d3_7=np.log(dv.iloc[-3:].mean() / dv.iloc[-7:].mean()))
        rows.append(dict(asset=a, t=t, **feat, fc=float((sd[: len(r5)] ** 2).sum()), real=float((r5 ** 2).sum()),
                         fc3=float((sd[:36] ** 2).sum()), real3=float((r5[:36] ** 2).sum())))
d = pd.DataFrame(rows)
d["lr"] = np.log(d.real / d.fc); d["lr3"] = np.log(d.real3 / d.fc3)
d["dow"] = d.t.dt.day_of_week; d["h"] = d.t.dt.hour; d["day"] = d.t.dt.date
print("all: mean log(real/fc) 24h %.3f  3h %.3f  std 24h %.3f" % (d.lr.mean(), d.lr3.mean(), d.lr.std()))
print(d.groupby("dow")[["lr", "lr3"]].mean().round(2).T.to_string())
print(d.groupby("h")[["lr", "lr3"]].mean().round(2).T.to_string())
print(d.groupby("day")[["lr"]].mean().round(2).T.to_string())
d.to_parquet(ROOT / "data/work/calib_24h.parquet")
for c in ["ratio", "d1_7", "d3_7", "l7_30", "mx7"]:
    print(c, "corr with lr: %.3f" % d[c].corr(d.lr))
cols = ["ratio", "d1_7", "d3_7", "l7_30", "mx7"]
X = np.column_stack([np.ones(len(d))] + [d[c] for c in cols]); b = np.linalg.lstsq(X, d.lr, rcond=None)[0]
res = d.lr - X @ b; print("OLS", dict(zip(["const"] + cols, b.round(3))), "R2 %.3f" % (1 - res.var() / d.lr.var()))
d.to_parquet(ROOT / "data/work/calib_24h.parquet")
