"""Diagnostic for crypto-1h: price CRPS vs vol CRPS of the model, and bias of simulated block vols.
Usage: PARAMS='{...}' python research/vol_block_diag.py START END [every_hours]"""
import os, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "models"))
from synth_lib.benchmark.generate_predictions import context_slice, load_minute_prices
from synth.validator.competition_config import CRYPTO_1H as C
from synth.validator.crps_calculation import calculate_crps_for_miner, calculate_vol_crps_for_miner, block_volatilities
import param_vol as M
lo, hi = pd.Timestamp(sys.argv[1], tz="UTC"), pd.Timestamp(sys.argv[2], tz="UTC")
ev = sys.argv[3] if len(sys.argv) > 3 else "5h"
rows = []
for a in ["BTC", "ETH", "SOL", "XRP"]:
    f = load_minute_prices(ROOT / "data/market_data", a, lo - pd.Timedelta(days=25), hi + pd.Timedelta(days=1))
    f = f.set_index("timestamp") if "timestamp" in f.columns else f
    close = pd.to_numeric(f.close, errors="coerce")
    for t in pd.date_range(lo, hi, freq=ev):
        ctx = context_slice(f, t, 3600, M.CONTEXT_DAYS)
        out = M.simulate(a, t.isoformat(), 60, 3600, 1000, context_prices=ctx)
        paths = np.asarray(out[2:], float)
        real = close.loc[t: t + pd.Timedelta(hours=1)].to_numpy(float)
        if len(real) != paths.shape[1] or not np.isfinite(real).all(): continue
        ps, pdet = calculate_crps_for_miner(paths, real, 60, C.scoring_intervals)
        vs, det = calculate_vol_crps_for_miner(paths, real, 60, C.vol_scoring_blocks)
        sv = block_volatilities(paths, 60)[:, 0]; rv = block_volatilities(real[None], 60)[0, 0]
        rows.append(dict(asset=a, t=t, price=ps, **{r["Interval"]: r["CRPS"] for r in pdet if r["Interval"] != "Overall"}, vol=vs, v60=det[0]["CRPS"] * det[0]["Weight"],
                         lr=np.log(rv / np.median(sv)), pit=(sv < rv).mean(), disp=np.std(np.log(sv))))
d = pd.DataFrame(rows)
print("n", len(d), "price %.2f vol %.2f (v60 %.2f)" % (d.price.mean(), d.vol.mean(), d.v60.mean()))
print("log(real vol / median sim vol): mean %.3f median %.3f std %.3f ; sim log-vol dispersion %.3f" % (d.lr.mean(), d.lr.median(), d.lr.std(), d.disp.mean()))
print(d.drop(columns=["asset", "t"]).mean().round(2).to_string())
print("PIT of real vol60 in sim:", np.histogram(d.pit, bins=10, range=(0, 1))[0])
