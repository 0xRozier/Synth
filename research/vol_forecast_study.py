"""Which predictors forecast the next hour's realized 1-minute volatility best?

Target: log std of 1-min log returns over [t, t+60m). Features use bars up to t-2m only (the prompt's
context_end). Fit on FIT window, report out-of-sample RMSE of log-vol on EVAL window (train period only).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
from synth_lib.benchmark.generate_predictions import load_minute_prices  # noqa: E402

FIT = ("2026-10-22", "2026-11-04")
EVAL = ("2026-11-04", "2026-11-17")


def features(asset: str) -> pd.DataFrame:
    f = load_minute_prices(ROOT / "data/market_data", asset, pd.Timestamp("2026-10-15", tz="UTC"), pd.Timestamp("2026-11-18", tz="UTC"))
    c = f["close"].astype(float)
    r = np.log(c).diff()
    r2 = r ** 2
    gk = 0.5 * np.log(f.high / f.low) ** 2 - (2 * np.log(2) - 1) * np.log(f.close / f.open) ** 2
    rows = {}
    # value known at bar label b covers r2 up to b (bar closes at b+1m): feature at prompt t uses labels <= t-2m
    def roll(x, m):
        return x.rolling(m, min_periods=max(2, m // 2)).mean()
    for m in (5, 15, 30, 60, 120, 240, 720, 1440, 4320):
        rows[f"rv{m}"] = 0.5 * np.log(roll(r2, m))
    for m in (15, 60, 240):
        rows[f"gk{m}"] = 0.5 * np.log(roll(gk, m))
    for hl in (15, 30, 60, 120):
        rows[f"ew{hl}"] = 0.5 * np.log(r2.ewm(halflife=hl).mean())
    feat = pd.DataFrame(rows).shift(1)  # label t-1 holds data through bar t-2 close... conservative: shift(2) below
    feat = feat.shift(1)
    target = 0.5 * np.log(r2[::-1].rolling(60, min_periods=50).mean()[::-1].shift(-1))  # returns of bars t..t+59
    df = feat.assign(target=target)
    idx = df.index
    df["hour"] = idx.hour
    df["wknd"] = (idx.dayofweek >= 5).astype(int)
    df["mo"] = idx.minute
    return df.iloc[::10].dropna()


def design(df, cols, season):
    X = [np.ones(len(df))] + [df[c].to_numpy() for c in cols]
    if season:
        for h in range(1, 24):
            X.append((df.hour == h).to_numpy(float))
        X.append(df.wknd.to_numpy(float))
    return np.column_stack(X)


def main():
    assets = sys.argv[1:] or ["BTC", "ETH", "SOL", "XRP"]
    specs = {
        "ew30 (naive)": (["ew30"], False, True),
        "rv60 (naive)": (["rv60"], False, True),
        "HAR rv60,rv240,rv1440": (["rv60", "rv240", "rv1440"], False, False),
        "HAR +season": (["rv60", "rv240", "rv1440"], True, False),
        "HAR15 +season": (["rv15", "rv60", "rv240", "rv1440", "rv4320"], True, False),
        "HAR15 gk +season": (["gk15", "gk60", "gk240", "rv1440", "rv4320"], True, False),
        "HAR all +season": (["rv5", "rv15", "rv30", "rv60", "rv120", "rv240", "rv720", "rv1440", "rv4320", "gk15", "gk60", "gk240", "ew15", "ew60"], True, False),
    }
    for a in assets:
        df = features(a)
        fit = df.loc[FIT[0]:FIT[1]]
        ev = df.loc[EVAL[0]:EVAL[1]]
        out = []
        for name, (cols, season, naive) in specs.items():
            if naive:
                pred = ev[cols[0]].to_numpy()
                pred = pred + (fit.target - fit[cols[0]]).mean()  # bias-corrected
            else:
                beta, *_ = np.linalg.lstsq(design(fit, cols, season), fit.target.to_numpy(), rcond=None)
                pred = design(ev, cols, season) @ beta
            err = ev.target.to_numpy() - pred
            out.append(f"{name}: rmse {np.sqrt(np.mean(err ** 2)):.4f}")
        print(a, " | ".join(out))


if __name__ == "__main__":
    main()
