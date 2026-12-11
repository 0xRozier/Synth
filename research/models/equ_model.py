"""Dedicated com-equ-24h model (XAU, SP500, WTIOIL, NVDAX, GOOGLX, TSLAX, AAPLX, SPCX).

Why a separate model: these assets trade 24/7 on Hyperliquid but their variance follows the US
market clock: ~x5-8 in the first half hour after the 9:30 New York open, spikes at 16:00 (close,
earnings after the bell), ~x0.3 at night and on weekends/holidays. The crypto model's 2-hour UTC
buckets cannot see that, and drift by an hour at each DST change.

Mechanics:
  * context closes are read at 5-minute resolution (resample last), so the model behaves the same
    on the judge's rebuilt history (one close every 5 min) and on a live minute feed;
  * each 5-min return's squared value is a variance sample for the 5 minutes ending at its stamp;
  * seasonal profile keyed by (day type, 15-min bucket of the New York clock), day type in
    {trading day, Saturday, Sunday, holiday}; estimated robustly (winsorized), shrunk to hourly,
    unit mean;
  * deseasonalized level: short EWM (time-based half-life) reverting to a long mean with tau;
  * paths: Gaussian or Student-t increments, per-path log-normal vol multiplier (eta),
    antithetic pairs and stratified multipliers, as in the crypto model.

Reads only context_prices (and nothing else): no lookahead.
"""

from __future__ import annotations

import hashlib
import json
import os
from statistics import NormalDist

import numpy as np
import pandas as pd

CONTEXT_DAYS = 30

DEFAULTS = dict(
    bucket=15,          # minutes per seasonal bucket (NY clock)
    shrink_h=0.3,       # shrink of the bucket profile toward its hour
    shrink_g=0.05,      # shrink toward 1
    prof_hl=0,          # days, half-life weighting of the seasonal profile samples (0 = equal weights)
    clip_q=0.995,       # winsorize variance samples at this quantile (profile and level)
    hl_short=240,       # minutes, half-life of the short level
    long_days=10,       # days of deseasonalized variance for the long level
    tau=360,            # minutes, reversion of short -> long along the horizon
    eta=0.35,           # per-path vol multiplier dispersion (log-normal sigma)
    nu=0,               # Student-t dof for increments (0 = Gaussian)
    scale=1.0,
    hol=True,           # NYSE holidays treated as their own day type
    fri_h=0,            # Friday from this NY hour on uses the Saturday profile (0 = off)
    wk_scale=1.0,       # extra variance multiplier on Saturday/Sunday steps
    min_prof=0.05,
    ern_k=0.0,          # variance bump after an earnings release (profile units), decaying over ern_decay min
    ern_decay=60,
    ern_excl=0,         # hours after past releases left out of the estimation (0 = off)
    ern_open=0.0,       # extra bump at the next NYSE open after a release
    argon_w=0.0,        # RESEARCH: share of paths from the argon champion (research/external)
)
P = {**DEFAULTS, **json.loads(os.environ.get("EQU_PARAMS", "{}"))}
# Per-asset overrides on top of P, e.g. {"XAU": {"scale": 0.9}}.
ASSET_P = json.loads(os.environ.get("EQU_ASSET_PARAMS", "{}"))

# NYSE full-day closures (public schedule, known years ahead). Half days (Nov 27, Dec 24) are left
# to the profile: the session runs until 13:00.
NYSE_HOLIDAYS = {
    "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
    "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18",
    "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
}
NY = "America/New_York"


def _rng(asset, start_time):
    seed = int(os.environ.get("SYNTH_BENCHMARK_SEED", "0"))
    key = int(hashlib.sha256(f"equ|{asset}|{start_time}".encode()).hexdigest()[:8], 16)
    return np.random.default_rng((seed * 1_000_003 + key) % 2**32)


def _closes(context_prices) -> pd.Series:
    c = context_prices["close"] if isinstance(context_prices, pd.DataFrame) else context_prices
    c = pd.to_numeric(c, errors="coerce")
    if not isinstance(c.index, pd.DatetimeIndex) and "timestamp" in getattr(context_prices, "columns", []):
        c.index = pd.to_datetime(context_prices["timestamp"], utc=True)
    if c.index.tz is None:
        c.index = c.index.tz_localize("UTC")
    return c.dropna()


def _day_type(local: pd.DatetimeIndex, p) -> np.ndarray:
    dow = np.asarray(local.dayofweek)
    t = np.zeros(len(local), dtype=int)          # 0 trading day
    t[dow == 5] = 1                              # Saturday
    t[dow == 6] = 2                              # Sunday
    if p["fri_h"]:  # Friday evening after fri_h (NY) behaves like the weekend
        t[(dow == 4) & (np.asarray(local.hour) >= p["fri_h"])] = 1
    if p["hol"]:
        hol = np.asarray(pd.Index(local.strftime("%Y-%m-%d")).isin(NYSE_HOLIDAYS))
        t[hol & (dow < 5)] = 3
    return t


def _keys(stamps_utc: pd.DatetimeIndex, p) -> np.ndarray:
    """Bucket key of the 5 minutes ENDING at each stamp (shift back 1 min to land inside them)."""
    local = (stamps_utc - pd.Timedelta(minutes=1)).tz_convert(NY)
    nb = 1440 // p["bucket"]
    b = (np.asarray(local.hour) * 60 + np.asarray(local.minute)) // p["bucket"]
    return _day_type(local, p) * nb + b


_VIEW = None


def earnings_times(asset):
    """Earnings release times for `asset` in the calendar view ($SYNTH_BENCHMARK_CALENDAR), UTC."""
    global _VIEW
    path = os.environ.get("SYNTH_BENCHMARK_CALENDAR")
    if not path or not os.path.exists(path):
        return pd.DatetimeIndex([], tz="UTC")
    if _VIEW is None or _VIEW[0] != path:
        v = pd.read_parquet(path)
        _VIEW = (path, v.assign(time_utc=pd.to_datetime(v["time_utc"], utc=True)))
    v = _VIEW[1]
    sel = v[(v["event"] == "EARNINGS") & v["scope"].map(lambda s: asset in str(s).split(","))]
    return pd.DatetimeIndex(sel["time_utc"])


def vol_path(context_prices, start_time, time_increment, time_length, p=P, asset=""):
    ern = earnings_times(asset) if asset else pd.DatetimeIndex([], tz="UTC")
    c = _closes(context_prices)
    last = float(c.iloc[-1])
    c5 = c.resample("5min", label="right", closed="right").last().dropna()
    r = np.log(c5).diff().dropna()
    gap = r.index.to_series().diff().dt.total_seconds().fillna(300).to_numpy() / 300.0
    ok = (gap <= 1.01) & np.isfinite(r.to_numpy())
    r = r[ok]
    if p["ern_excl"] and len(ern):  # drop the hours after past releases from the estimation
        keep = np.ones(len(r), bool)
        for e in ern:
            keep &= ~((r.index > e) & (r.index <= e + pd.Timedelta(hours=p["ern_excl"])))
        r = r[keep]
    v = r.to_numpy() ** 2 / 5.0                                     # per-minute variance sample
    cap = np.quantile(v, p["clip_q"]) if len(v) > 50 else np.inf
    vc = np.minimum(v, cap)
    base = vc.mean()

    nb = 1440 // p["bucket"]
    nk = 4 * nb
    k = _keys(r.index, p)
    tmin = (r.index - r.index[-1]).total_seconds().to_numpy() / 60.0   # minutes, <= 0
    pw = 0.5 ** (-tmin / (p["prof_hl"] * 1440)) if p["prof_hl"] else np.ones(len(vc))
    sums = np.bincount(k, weights=vc * pw, minlength=nk)
    cnt = np.bincount(k, weights=pw, minlength=nk)
    pbase = (vc * pw).sum() / pw.sum()  # profile normalised by its own (weighted) mean
    fine = np.where(cnt > 0, sums / np.maximum(cnt, 1e-12) / pbase, np.nan)
    per_h = 60 // p["bucket"]
    hk = k // per_h
    hs = np.bincount(hk, weights=vc * pw, minlength=nk // per_h)
    hc = np.bincount(hk, weights=pw, minlength=nk // per_h)
    hourly = np.where(hc > 0, hs / np.maximum(hc, 1e-12) / pbase, np.nan)
    # day types never seen in the context (e.g. no holiday): fall back to the weekend profile
    for dt_ in range(4):
        sl = slice(dt_ * 24, (dt_ + 1) * 24)
        if not np.isfinite(hourly[sl]).any():
            hourly[sl] = hourly[1 * 24: 2 * 24] if dt_ == 3 and np.isfinite(hourly[24:48]).any() else 1.0
    hourly = np.where(np.isfinite(hourly), hourly, 1.0)
    coarse = hourly[np.arange(nk) // per_h]
    prof = np.where(np.isfinite(fine), (1 - p["shrink_h"]) * fine + p["shrink_h"] * coarse, coarse)
    prof = (1 - p["shrink_g"]) * prof + p["shrink_g"]
    prof = np.maximum(prof, p["min_prof"])

    d = vc / prof[k]
    tmin = (r.index - r.index[-1]).total_seconds().to_numpy() / 60.0   # minutes, <= 0
    w = 0.5 ** (-tmin / p["hl_short"])
    short = float((w * d).sum() / w.sum())
    long_mask = tmin > -p["long_days"] * 1440
    long = float(d[long_mask].mean())

    n = time_increment // 60
    steps = time_length // time_increment
    t0 = pd.Timestamp(start_time)
    t0 = t0.tz_localize("UTC") if t0.tzinfo is None else t0.tz_convert("UTC")
    ends = t0 + pd.to_timedelta((np.arange(steps) + 1) * n, unit="min")
    kf = _keys(pd.DatetimeIndex(ends), p)
    fac = prof[kf]
    if p["wk_scale"] != 1.0:
        fac = np.where(np.isin(kf // nb, (1, 2)), fac * p["wk_scale"], fac)
    if p["ern_k"] and len(ern):
        endm = (np.arange(steps) + 1) * n
        for e in ern:
            dt = endm - (e - t0).total_seconds() / 60.0
            fac = fac + np.where(dt > 0, p["ern_k"] * np.exp(-np.maximum(dt - n, 0) / p["ern_decay"]), 0.0)
            if p["ern_open"]:  # next NYSE open after the release
                ny = e.tz_convert("America/New_York")
                op = (ny.normalize() + pd.Timedelta(days=1, minutes=570))
                while op.dayofweek >= 5:
                    op += pd.Timedelta(days=1)
                dto = endm - (op.tz_convert("UTC") - t0).total_seconds() / 60.0
                fac = fac + np.where(dto > 0, p["ern_open"] * np.exp(-np.maximum(dto - n, 0) / 30.0), 0.0)
    mins = (np.arange(steps) + 0.5) * n
    level = long + (short - long) * np.exp(-mins / p["tau"])
    var = level * fac * n * p["scale"] ** 2
    return np.sqrt(var), last


_ARGON = None


def _argon():
    global _ARGON
    if _ARGON is None:
        import importlib.util
        from pathlib import Path
        f = Path(__file__).resolve().parents[1] / "external" / "argon_modeling.py"
        spec = importlib.util.spec_from_file_location("argon_ext", f)
        _ARGON = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_ARGON)
    return _ARGON


def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    p = {**P, **ASSET_P.get(asset, {})}
    k = 2 * int(round(p["argon_w"] * num_simulations / 2))
    if k > 0:
        a = _own(asset, start_time, time_increment, time_length, num_simulations - k, context_prices, p)
        ctx = context_prices.loc[context_prices.index[-1] - pd.Timedelta(days=7):]
        b = _argon().simulate(asset, start_time, time_increment, time_length, k, context_prices=ctx)
        pa, pb = np.asarray(a[2:], float), np.asarray(b[2:], float)
        if np.isfinite(pb).all() and pb.shape[1] == pa.shape[1]:
            pb = pb * (pa[0, 0] / pb[:, :1])
            return (start_time, time_increment, *[r.tolist() for r in np.vstack([pa, pb])])
    return _own(asset, start_time, time_increment, time_length, num_simulations, context_prices, p)


def _own(asset, start_time, time_increment, time_length, num_simulations, context_prices, p):
    sd, last = vol_path(context_prices, start_time, time_increment, time_length, p, asset)
    rng = _rng(asset, start_time)
    steps = len(sd)
    half = num_simulations // 2
    u = (np.arange(half) + rng.random(half)) / half
    rng.shuffle(u)
    zq = np.array([NormalDist().inv_cdf(min(max(x, 1e-9), 1 - 1e-9)) for x in u])
    mult = np.exp(p["eta"] * zq - 0.5 * p["eta"] ** 2)
    if p["nu"] and p["nu"] > 2:
        z = rng.standard_t(p["nu"], size=(half, steps)) * np.sqrt((p["nu"] - 2) / p["nu"])
    else:
        z = rng.standard_normal((half, steps))
    m = np.concatenate([mult, mult])
    z = np.vstack([z, -z])
    if m.shape[0] < num_simulations:  # odd count: one extra plain path
        m = np.append(m, 1.0)
        z = np.vstack([z, rng.standard_normal((1, steps))])
    sdp = sd[None, :] * m[:, None]
    inc = z * sdp - 0.5 * sdp ** 2
    logp = np.concatenate([np.zeros((inc.shape[0], 1)), np.cumsum(inc, axis=1)], axis=1)
    paths = last * np.exp(logp)
    return (start_time, time_increment, *[row.tolist() for row in paths])
