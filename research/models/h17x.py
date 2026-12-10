"""H-0017 candidate: H-0016 plus (1) a minute-of-hour variance profile pooled over all hours (minutes
:00-:04 run hotter than :55-:59), estimated on the context and used both to deseasonalize the past and to
project the horizon; (2) antithetic innovations; (3) stratified per-path vol multipliers. Ideas from the
public gemini-4-argon report (synthdataco/autoquant, campaign 6, MIT), reimplemented here.
H-0016 candidate: H-0015 with event bumps aligned on the step that contains the event (step j covers
minutes (j, j+1] after t0; H-0015 used the step midpoint and missed the release minute), per-event-type
amplitudes for crypto-1h (CPI/NFP x2, PPI x1.5, GDP/PCE/retail sales x0.5) and a larger 9:30/10:00 ET bump
in crypto-1h. H-0015: H-0014 plus, for both competitions, a variance bump after 9:30 (NYSE open) and
10:00 New York time on weekdays (us_factor). H-0014 added, for crypto-1h, a mixture of distributions: 25% of the paths follow a
slow volatility forecast (7-day level, half-life 240 min). H-0012 added a variance bump after scheduled macro events read from
$SYNTH_BENCHMARK_CALENDAR (FRED releases, FOMC, EIA for WTIOIL, NYSE closures).

Generated from research/models/param_vol.py; parameters fixed per competition, chosen on research
data 2026-10-06 -> 2026-11-17 (before the dev split) with research/quick_eval.py.
"""

from __future__ import annotations

import hashlib
import json
import os

from statistics import NormalDist

import numpy as np
import pandas as pd

DEFAULTS = dict(context_days=14, hl_short=240, long_days=7, tau=360, shrink=0.3, eta=0.0, nu=0, scale=1.0,
                season=True, phi=0.0, est="cc", gk_w=1.0, clip=0.0, bucket=60, wk=False, shrink_fine=0.5, hl_fast=0, tau_fast=10, w_fast=1.0, sv_std=0.0, sv_hl=15.0, lvl="mix", eta_up=0.0, ev_k=0.0, ev_decay=30.0, ev_pre=0.0, long_est="mean", long_q=0.5)
PARAMS_24H = {**DEFAULTS, "moh": 1.0, "moh_period": 60, "anti": True, "strat": True, "nu": 0, "eta": 0.45, "hl_short": 120, "context_days": 30, "scale": 0.9, "wk": True,
              "shrink_fine": 0.2, "shrink": 0.6, "bucket": 120, "ev_k": 2.0, "ev_decay": 120.0,
              "us_k": 0.5, "us_decay": 60.0, "us_times": "570,600"}
PARAMS_1H = {**DEFAULTS, "moh": 1.0, "moh_period": 60, "anti": True, "strat": True, "nu": 10, "eta": 0.3, "hl_short": 30, "tau": 180, "long_days": 2, "shrink": 0.6,
             "context_days": 21, "scale": 0.9, "ev_k": 15.0, "ev_decay": 4.0,
             "ev_mult": {"CPI": 2.0, "NFP": 2.0, "PPI": 1.5, "GDP": 0.5, "PCE": 0.5, "RETAIL_SALES": 0.5},
             "mix": {"hl_short": 240, "long_days": 7, "tau": 360}, "mix_w": 0.25,
             "us_k": 2.0, "us_decay": 15.0, "us_times": "570,600"}
PARAMS_1H = {**PARAMS_1H, "fb_a": 0.0, "fb_b": 0.0, **json.loads(os.environ.get("P1H", "{}"))}
PARAMS_24H = {**PARAMS_24H, "fb_a": 0.0, "fb_b": 0.0, **json.loads(os.environ.get("P24H", "{}"))}
P = PARAMS_24H
_ND = NormalDist()
CONTEXT_DAYS = 30


def _rng(asset, start_time):
    seed = int(os.environ.get("SYNTH_BENCHMARK_SEED", "0"))
    key = int(hashlib.sha256(f"{asset}|{start_time}".encode()).hexdigest()[:8], 16)
    return np.random.default_rng([seed, key])


def _closes(context_prices) -> pd.Series:
    c = context_prices["close"] if isinstance(context_prices, pd.DataFrame) else context_prices
    c = pd.to_numeric(c, errors="coerce")
    if not isinstance(c.index, pd.DatetimeIndex):
        c.index = pd.to_datetime(context_prices["timestamp"], utc=True) if "timestamp" in getattr(context_prices, "columns", []) else c.index
    return c


_VIEW = None


def asset_of(p):
    return p.get("_asset", "")


def event_factor(asset, t0, steps, n, p):
    """Variance multiplier per step from scheduled events in the calendar ($SYNTH_BENCHMARK_CALENDAR):
    1 + ev_k * exp(-(minutes since event) / ev_decay) after an event, ev_pre for the 15 minutes before."""
    global _VIEW
    fac = np.ones(steps)
    path = os.environ.get("SYNTH_BENCHMARK_CALENDAR")
    if not path or not os.path.exists(path):
        return fac
    if _VIEW is None or _VIEW[0] != path:  # reload if the calendar view file changes
        v = pd.read_parquet(path)
        _VIEW = (path, v.assign(time_utc=pd.to_datetime(v["time_utc"], utc=True)))
    v = _VIEW[1]
    mask = v["scope"].map(lambda s: s == "all" or asset in str(s).split(","))
    horizon_end = t0 + pd.Timedelta(minutes=steps * n)
    sel = v.loc[mask & (v.time_utc > t0 - pd.Timedelta(hours=3)) & (v.time_utc < horizon_end)]
    ev = sel["time_utc"]
    kmul = [(p.get("ev_mult") or {}).get(str(e), 1.0) for e in sel["event"]] if "event" in sel else [1.0] * len(sel)
    mids = np.arange(steps) * n + n  # step end: step j covers (j*n, (j+1)*n] minutes after t0
    for et, km in zip(ev, kmul):
        dt = mids - (et - t0).total_seconds() / 60.0  # minutes after the event
        after = dt >= 0
        fac = fac + np.where(after, km * p["ev_k"] * np.exp(-np.maximum(dt, 0) / p["ev_decay"]), 0.0)
        fac = fac + np.where((dt < 0) & (dt > -15), p["ev_pre"], 0.0)
    return fac


def us_factor(t0, steps, n, p):
    """Variance multiplier for recurring US weekday times (minutes after midnight New York time:
    570 = 9:30 NYSE open, 600 = 10:00 data releases): 1 + us_k * exp(-(minutes since) / us_decay)."""
    fac = np.ones(steps)
    mids = np.arange(steps) * n + n  # step end: step j covers (j*n, (j+1)*n] minutes after t0
    ny = t0.tz_convert("America/New_York")
    for dd in (-1, 0, 1, 2):
        day = (ny + pd.Timedelta(days=dd)).normalize()
        if day.dayofweek >= 5:
            continue
        for m in [int(x) for x in str(p["us_times"]).split(",") if x]:
            et = day + pd.Timedelta(minutes=m)
            dt = mids - (et - ny).total_seconds() / 60.0
            fac = fac + np.where(dt >= 0, p["us_k"] * np.exp(-np.maximum(dt, 0) / p["us_decay"]), 0.0)
    return fac


def vol_profile(context_prices, start_time, time_increment, time_length, p=P):
    """Per-step log-return std along the horizon (length steps), plus last close."""
    c = _closes(context_prices).dropna()
    last = float(c.iloc[-1])
    r = np.log(c).diff().dropna()
    r = r[np.isfinite(r)]
    # returns spanning gaps of more than one minute are scaled back to one minute
    gap = np.maximum(r.index.to_series().diff().dt.total_seconds().fillna(60).to_numpy() / 60.0, 1.0)
    r2 = (r.to_numpy() ** 2) / gap
    if p["est"] == "bpv":
        a = np.abs(r.to_numpy()) / np.sqrt(gap)
        bp = (np.pi / 2) * a * np.concatenate([[a[0]], a[:-1]])
        r2 = bp * (r2.mean() / bp.mean())
    if p["clip"] > 0:
        # winsorize squared returns at clip x a rolling 1-day median level: spikes are transient
        med = pd.Series(r2).rolling(1440, min_periods=60).median().bfill().to_numpy()
        r2 = np.minimum(r2, p["clip"] * med)
    if p["est"] == "gk" and isinstance(context_prices, pd.DataFrame) and {"open", "high", "low"} <= set(context_prices.columns):
        f = context_prices[["open", "high", "low", "close"]].apply(pd.to_numeric, errors="coerce").reindex(r.index)
        gk = 0.5 * np.log(f.high / f.low) ** 2 - (2 * np.log(2) - 1) * np.log(f.close / f.open) ** 2
        gk = gk.to_numpy()
        ok = np.isfinite(gk) & (gk >= 0)
        # Garman-Klass measures within-bar variance; scale it to close-to-close level on the context
        ratio = r2[ok].mean() / gk[ok].mean() if gk[ok].mean() > 0 else 1.0
        w = p["gk_w"]
        r2 = np.where(ok, w * gk * ratio + (1 - w) * r2, r2)
    base = r2.mean()
    nb = 1440 // p["bucket"]

    def keys(idx_minutes_of_day, weekend):
        k = (idx_minutes_of_day // p["bucket"]).astype(int) % nb
        return k + (nb * weekend.astype(int) if p["wk"] else 0)

    mod = np.asarray(r.index.hour * 60 + r.index.minute)
    wkd = np.asarray(r.index.dayofweek >= 5)
    hours = np.asarray(r.index.hour)
    nk = nb * (2 if p["wk"] else 1)
    if p["season"] and len(r2) > 3 * 1440:
        hprof = np.array([r2[hours == h].mean() if (hours == h).any() else base for h in range(24)]) / base
        hprof = (1 - p["shrink"]) * hprof + p["shrink"]
        k = keys(mod, wkd)
        sums = np.bincount(k, weights=r2, minlength=nk)
        cnt = np.bincount(k, minlength=nk)
        fine = np.where(cnt > 0, sums / np.maximum(cnt, 1) / base, np.nan)
        coarse = np.array([hprof[(kk % nb) * p["bucket"] // 60] for kk in range(nk)])
        if p["bucket"] < 60 or p["wk"]:
            prof = np.where(np.isfinite(fine), (1 - p["shrink_fine"]) * fine + p["shrink_fine"] * coarse, coarse)
        else:
            prof = coarse
        prof = np.maximum(prof, 0.05)
    else:
        k = keys(mod, wkd)
        prof = np.ones(nk)
    d2 = r2 / prof[k]
    moh_prof = None
    if p.get("moh", 0) > 0 and len(d2) > 2 * 1440:
        # minute-of-hour variance profile pooled over all hours, unit mean; deseasonalizes the past too
        per = int(p["moh_period"])
        mm = np.asarray(r.index.minute) % per
        sums = np.bincount(mm, weights=np.minimum(d2, np.quantile(d2, 0.995)), minlength=per)
        cnt = np.bincount(mm, minlength=per)
        prof_m = sums / np.maximum(cnt, 1)
        prof_m = prof_m / prof_m.mean()
        moh_prof = (1 - p["moh"]) + p["moh"] * prof_m
        d2 = d2 / moh_prof[mm]
    s = pd.Series(d2)
    short = float(s.ewm(halflife=p["hl_short"]).mean().iloc[-1])
    long_n = int(p["long_days"] * 1440)
    long = float(d2[-long_n:].mean())
    if p["long_est"] == "median_daily":
        nd = max(int(p["long_days"]), 1)
        days = [d2[len(d2) - (i + 1) * 1440: len(d2) - i * 1440].mean() for i in range(nd) if len(d2) >= (i + 1) * 1440]
        if days:
            long = float(np.quantile(days, p["long_q"]))
    n = time_increment // 60
    steps = time_length // time_increment
    t0 = pd.Timestamp(start_time)
    t0 = t0.tz_localize("UTC") if t0.tzinfo is None else t0
    mins = np.arange(steps) * n + n / 2.0  # step midpoints, minutes ahead
    level = long + (short - long) * np.exp(-mins / p["tau"])
    if p["lvl"] == "max":
        level = np.maximum(level, long)
    if p["hl_fast"]:
        fast = float(s.ewm(halflife=p["hl_fast"]).mean().iloc[-1])
        level = level + p["w_fast"] * (fast - short) * np.exp(-mins / p["tau_fast"])
        level = np.maximum(level, 0.25 * long)
    # per-minute seasonal factor averaged over each step's minutes
    fac = np.empty(steps)
    for j in range(steps):
        ts = t0 + pd.to_timedelta(np.arange(j * n, (j + 1) * n) + 1, unit="min")
        kk = keys(np.asarray(ts.hour * 60 + ts.minute), np.asarray(ts.dayofweek >= 5))
        fac[j] = prof[kk].mean()
    if moh_prof is not None:
        per = int(p["moh_period"])
        mf = np.empty(steps)
        for j in range(steps):
            ts = t0 + pd.to_timedelta(np.arange(j * n, (j + 1) * n) + 1, unit="min")
            mf[j] = moh_prof[np.asarray(ts.minute) % per].mean()
        fac = fac * mf
    if p["ev_k"] > 0:
        fac = fac * event_factor(asset_of(p), t0, steps, n, p)
    if p.get("us_k", 0) > 0:
        fac = fac * us_factor(t0, steps, n, p)
    var = level * fac * n * p["scale"] ** 2
    return np.sqrt(var), last


def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    P = PARAMS_1H if time_length <= 3600 else PARAMS_24H
    ctx = context_prices
    if hasattr(ctx, "index") and isinstance(ctx.index, pd.DatetimeIndex) and len(ctx):
        ctx = ctx.loc[ctx.index[-1] - pd.Timedelta(days=P["context_days"]):]
    sd, last = vol_profile(ctx, start_time, time_increment, time_length, {**P, "_asset": asset})
    rng = _rng(asset, start_time)
    steps = len(sd)
    if P.get("mix_w", 0) > 0:
        # mixture of distributions: a share mix_w of the paths follows a second (slower) vol forecast
        sd2, _ = vol_profile(ctx, start_time, time_increment, time_length, {**P, **P["mix"], "_asset": asset})
        k = int(round(P["mix_w"] * num_simulations))
        sd = np.vstack([np.repeat(sd[None, :], num_simulations - k, 0), np.repeat(sd2[None, :], k, 0)])
    if P["nu"] and P["nu"] > 2:
        z = rng.standard_t(P["nu"], size=(num_simulations, steps)) * np.sqrt((P["nu"] - 2) / P["nu"])
    else:
        z = rng.standard_normal((num_simulations, steps))
    if P["eta"] > 0:
        if P.get("strat"):
            # stratified vol multipliers: one draw in each 1/N quantile slice, randomly assigned to paths
            u = (np.arange(num_simulations) + rng.random(num_simulations)) / num_simulations
            zq = np.array([_ND.inv_cdf(float(x)) for x in u])
            zz = rng.permutation(zq)[:, None]
        else:
            zz = rng.standard_normal((num_simulations, 1))
        mult = np.exp(P["eta"] * zz - P["eta"] ** 2 / 2)
    else:
        mult = 1.0
    if P["phi"]:
        # AR(1) in standardized increments, unit marginal variance: short-horizon momentum
        phi = P["phi"]
        e = z * np.sqrt(1 - phi ** 2)
        ar = np.empty_like(z)
        ar[:, 0] = z[:, 0]
        for j in range(1, steps):
            ar[:, j] = phi * ar[:, j - 1] + e[:, j]
        z = ar
    if P["eta_up"] > 0:
        zz = rng.standard_normal((num_simulations, 1))
        mult = mult * np.exp(P["eta_up"] * np.maximum(zz, 0.0))
    if P["sv_std"] > 0:
        # within-path stochastic log-vol: OU with stationary std sv_std, half-life sv_hl minutes
        n_min = time_increment / 60.0
        a = 0.5 ** (n_min / P["sv_hl"])
        x = np.empty((num_simulations, steps))
        x[:, 0] = rng.standard_normal(num_simulations) * P["sv_std"]
        eps = rng.standard_normal((num_simulations, steps)) * P["sv_std"] * np.sqrt(1 - a * a)
        for j in range(1, steps):
            x[:, j] = a * x[:, j - 1] + eps[:, j]
        mult = mult * np.exp(x - P["sv_std"] ** 2)  # E[exp(2x)] = exp(2 s^2): keeps variance unbiased
    if P.get("anti"):
        # antithetic innovations: path i + N/2 mirrors path i
        h = num_simulations // 2
        z[h: 2 * h] = -z[:h]
    if P["fb_a"] > 0:
        # GARCH(1,1) feedback inside each path on standardized shocks: a big move raises the next steps' vol;
        # h has stationary mean 1, so the forecast variance level is kept
        a_, b_ = P["fb_a"], P["fb_b"]
        h = np.ones(num_simulations)
        e = np.empty_like(z)
        for j in range(steps):
            e[:, j] = z[:, j] * np.sqrt(h)
            h = (1 - a_ - b_) + a_ * e[:, j] ** 2 + b_ * h
        z = e
    sdm = sd if sd.ndim == 2 else sd[None, :]
    inc = z * sdm * mult
    inc -= 0.5 * (sdm * mult) ** 2  # martingale in price
    paths = last * np.exp(np.concatenate([np.zeros((num_simulations, 1)), np.cumsum(inc, axis=1)], axis=1))
    return (start_time, time_increment, *[p.tolist() for p in paths])
