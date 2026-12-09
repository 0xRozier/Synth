"""Parametric volatility model for research sweeps. Parameters come from the PARAMS env var (JSON),
overriding DEFAULTS. A candidate copies this file and hardcodes its parameters.

Per-step log-return variance, m minutes ahead:
    v(m) = [long + (short - long) * exp(-m / tau)] * season(hour(t+m))^2 * scale^2
  - short: EWMA (half-life `hl_short` minutes) of deseasonalized squared 1-min returns
  - long:  mean of deseasonalized squared 1-min returns over the last `long_days`
  - season: hour-of-day volatility ratio over the context, shrunk toward 1 by `shrink`
Each path draws a vol multiplier exp(eta * Z - eta^2 / 2) (vol of vol); innovations are Student-t(nu)
scaled to unit variance (nu <= 0 means Gaussian). Zero drift.
"""
from __future__ import annotations

import hashlib
import json
import os

import numpy as np
import pandas as pd

DEFAULTS = dict(context_days=14, hl_short=240, long_days=7, tau=360, shrink=0.3, eta=0.0, nu=0, scale=1.0,
                season=True, phi=0.0, est="cc", gk_w=1.0, clip=0.0, bucket=60, wk=False, shrink_fine=0.5, hl_fast=0, tau_fast=10, w_fast=1.0, sv_std=0.0, sv_hl=15.0, lvl="mix", eta_up=0.0, ev_k=0.0, ev_decay=30.0, ev_pre=0.0, long_est="mean", long_q=0.5, adapt="none", eta_pow=1.0, eta_min=0.05, eta_max=1.2, vov_days=14, emp_shrink=0.0, emp_scale=1.0, xw=0.0, x_hl=0, mix=None, mix_w=0.0, mix_mode="paths", tz="UTC", us_k=0.0, us_decay=5.0, us_times="510,570,600", us_pre=0.0, us_est=0.0, us_win=15, dow_scale=None, align="end", ev_mult=None, moh=0.0, moh_back=False, moh_period=30, strat=False, anti=False, fwd_pow=1.0, back_ev=0.0, eta_tot=1.0, sig_step=0.0)
P = {**DEFAULTS, **json.loads(os.environ.get("PARAMS", "{}"))}
CONTEXT_DAYS = int(P["context_days"])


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
    if _VIEW is None or _VIEW[0] != path:  # reload when the calendar view changes (research per-day views)
        v = pd.read_parquet(path)
        _VIEW = (path, v.assign(time_utc=pd.to_datetime(v["time_utc"], utc=True)))
    v = _VIEW[1]
    mask = v["scope"].map(lambda s: s == "all" or asset in str(s).split(","))
    horizon_end = t0 + pd.Timedelta(minutes=steps * n)
    sel = v.loc[mask & (v.time_utc > t0 - pd.Timedelta(hours=3)) & (v.time_utc < horizon_end)]
    ev = sel["time_utc"]
    kmul = [(p["ev_mult"] or {}).get(str(e), 1.0) for e in sel["event"]] if "event" in sel else [1.0] * len(sel)
    # step j covers (j*n, (j+1)*n] minutes after t0: an event at minute e falls in the step that ends at or after e
    mids = np.arange(steps) * n + (n if p.get("align", "end") == "end" else n / 2.0)
    for et, km in zip(ev, kmul):
        dt = mids - (et - t0).total_seconds() / 60.0  # minutes after the event
        after = dt >= 0
        fac = fac + np.where(after, km * p["ev_k"] * np.exp(-np.maximum(dt, 0) / p["ev_decay"]), 0.0)
        fac = fac + np.where((dt < 0) & (dt > -15), p["ev_pre"], 0.0)
    return fac


def us_factor(t0, steps, n, p):
    """Variance multiplier for recurring US weekday times (minutes after midnight New York time,
    e.g. 510 = 8:30 data releases, 570 = 9:30 NYSE open, 600 = 10:00 releases)."""
    fac = np.ones(steps)
    mids = np.arange(steps) * n + (n if p.get("align", "end") == "end" else n / 2.0)
    ny = t0.tz_convert("America/New_York")
    for dd in (-1, 0, 1, 2):
        day = (ny + pd.Timedelta(days=dd)).normalize()
        if day.dayofweek >= 5:
            continue
        for spec in [x for x in str(p["us_times"]).split(",") if x]:
            # "570" every weekday, "510@3" only that weekday (0 = Monday)
            m, _, dw = spec.partition("@")
            if dw and int(dw) != day.dayofweek:
                continue
            et = day + pd.Timedelta(minutes=int(m))
            dt = mids - (et - ny).total_seconds() / 60.0
            fac = fac + np.where(dt >= 0, p["us_k"] * np.exp(-np.maximum(dt, 0) / p["us_decay"]), 0.0)
            fac = fac + np.where((dt < 0) & (dt > -10), p["us_pre"], 0.0)
    return fac


def past_event_factor(asset, idx, p):
    """Variance multiplier at past minutes idx (each minute covers (ts - 1 min, ts]) from calendar events and
    the recurring US weekday times, with the same kernels as the forward bumps."""
    fac = np.ones(len(idx))
    if len(idx) == 0:
        return fac
    tmin = idx.asi8 // 60_000_000_000 if idx.asi8[0] > 1e17 else idx.asi8 // 60_000_000
    path = os.environ.get("SYNTH_BENCHMARK_CALENDAR")
    evs = []
    if p["ev_k"] > 0 and path and os.path.exists(path):
        v = pd.read_parquet(path)
        v = v.assign(time_utc=pd.to_datetime(v["time_utc"], utc=True))
        m = v["scope"].map(lambda sc: sc == "all" or asset in str(sc).split(","))
        v = v[m & (v.time_utc >= idx[0] - pd.Timedelta(hours=3)) & (v.time_utc <= idx[-1])]
        for et, e in zip(v.time_utc, v.event):
            evs.append((et, (p["ev_mult"] or {}).get(str(e), 1.0) * p["ev_k"], p["ev_decay"]))
    if p["us_k"] > 0:
        d0 = idx[0].tz_convert("America/New_York").date()
        d1 = idx[-1].tz_convert("America/New_York").date()
        for dd in pd.date_range(d0, d1, freq="1D"):
            if dd.dayofweek >= 5:
                continue
            d = pd.Timestamp(dd.date()).tz_localize("America/New_York")  # local midnight, DST-safe
            for spec in [x for x in str(p["us_times"]).split(",") if x]:
                m0, _, dw = spec.partition("@")
                if dw and int(dw) != d.dayofweek:
                    continue
                evs.append((d + pd.Timedelta(minutes=int(m0)), p["us_k"], p["us_decay"]))
    for et, k, dec in evs:
        e = et.value // 60_000_000_000
        dt = (tmin - e).astype(float)
        sel = (dt >= 0) & (dt < 10 * dec)
        fac[sel] += k * np.exp(-dt[sel] / dec)
    return fac


STATE: dict = {}
CROSS: dict = {}  # research only: other assets' contexts, set by research/quick_eval.py (XASSET)


def eta_of(p):
    eta = p["eta"]
    if p["adapt"] == "ratio":
        eta = eta * STATE.get("ratio", 1.0) ** (p["eta_pow"] / 2)
    elif p["adapt"] == "vov" and STATE.get("vov") is not None:
        eta = p["eta"] * STATE["vov"]  # eta here is a multiplier on realized vol-of-vol
    elif p["adapt"] == "both" and STATE.get("vov") is not None:
        eta = p["eta"] * STATE["vov"] * STATE.get("ratio", 1.0) ** (p["eta_pow"] / 2)
    return float(np.clip(eta, p["eta_min"], p["eta_max"]))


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

    li = r.index.tz_convert(p["tz"]) if p["tz"] != "UTC" else r.index  # local clock for the intraday profile
    mod = np.asarray(li.hour * 60 + li.minute)
    wkd = np.asarray(li.dayofweek >= 5)
    hours = np.asarray(li.hour)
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
    if p["back_ev"] > 0:
        # remove scheduled-event bursts from the past so they do not inflate the recent level
        d2 = d2 / (1 + p["back_ev"] * (past_event_factor(asset_of(p), r.index, p) - 1))
    moh_prof = None
    if p["moh"] > 0 and len(d2) > 2 * 1440:
        # minute-of-half-hour profile pooled over all hours (minute bucket of the return's end minute)
        per = int(p["moh_period"])
        mm = np.asarray(r.index.minute) % per
        sums = np.bincount(mm, weights=np.minimum(d2, np.quantile(d2, 0.995)), minlength=per)
        cnt = np.bincount(mm, minlength=per)
        prof_m = sums / np.maximum(cnt, 1)
        prof_m = prof_m / prof_m.mean()
        moh_prof = (1 - p["moh"]) + p["moh"] * prof_m
        if p["moh_back"]:
            d2 = d2 / moh_prof[mm]
    s = pd.Series(d2)
    short = float(s.ewm(halflife=p["hl_short"]).mean().iloc[-1])
    long_n = int(p["long_days"] * 1440)
    long = float(d2[-long_n:].mean())
    if p.get("x_hl"):
        STATE["xratio"] = float(s.ewm(halflife=p["x_hl"]).mean().iloc[-1]) / long if long > 0 else 1.0
    if p["xw"] > 0 and CROSS and not p.get("_nocross"):
        lr = []
        for a, cx in CROSS.items():
            vol_profile(cx, start_time, time_increment, time_length,
                        {**p, "_asset": a, "_nocross": True, "ev_k": 0.0, "adapt": "none"})
            x = STATE.get("xratio") if p.get("x_hl") else STATE.get("ratio")
            if x and np.isfinite(x) and x > 0:
                lr.append(np.log(x))
        if lr and long > 0 and short > 0:
            short = long * float(np.exp((1 - p["xw"]) * np.log(short / long) + p["xw"] * np.mean(lr)))
    if p["long_est"] == "median_daily":
        nd = max(int(p["long_days"]), 1)
        days = [d2[len(d2) - (i + 1) * 1440: len(d2) - i * 1440].mean() for i in range(nd) if len(d2) >= (i + 1) * 1440]
        if days:
            long = float(np.quantile(days, p["long_q"]))
    elif p["long_est"] == "geo":
        # geometric mean of daily variances: a single shock day pulls it less than the arithmetic mean
        nd = max(int(p["long_days"]), 1)
        days = [d2[len(d2) - (i + 1) * 1440: len(d2) - i * 1440].mean() for i in range(nd) if len(d2) >= (i + 1) * 1440]
        days = [x for x in days if x > 0]
        if days:
            long = float(np.exp(np.mean(np.log(days))))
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
        ts = ts.tz_convert(p["tz"]) if p["tz"] != "UTC" else ts
        kk = keys(np.asarray(ts.hour * 60 + ts.minute), np.asarray(ts.dayofweek >= 5))
        fac[j] = (prof[kk] ** p["fwd_pow"]).mean()
    if moh_prof is not None:
        per = int(p["moh_period"])
        mf = np.empty(steps)
        for j in range(steps):
            ts = t0 + pd.to_timedelta(np.arange(j * n, (j + 1) * n) + 1, unit="min")
            mf[j] = moh_prof[np.asarray(ts.minute) % per].mean()
        fac = fac * mf
    if p["ev_k"] > 0:
        fac = fac * event_factor(asset_of(p), t0, steps, n, p)
    if p["us_est"] > 0:
        # in-context size of the bump: deseasonalized variance in the us_win minutes after each anchor
        # (weekdays, New York time) over the weekday mean, mapped to the k of an exponential decay
        ny = r.index.tz_convert("America/New_York")
        m_ny = np.asarray(ny.hour * 60 + ny.minute)
        wd = np.asarray(ny.dayofweek < 5)
        hit = np.zeros(len(d2), bool)
        for spec in [x for x in str(p["us_times"]).split(",") if x]:
            m0 = int(spec.partition("@")[0])
            hit |= wd & (m_ny >= m0) & (m_ny < m0 + p["us_win"])
        if hit.sum() > 60 and wd.sum() > 0:
            excess = d2[hit].mean() / d2[wd & ~hit].mean() - 1.0
            w = p["us_win"]
            mean_bump = p["us_decay"] / w * (1 - np.exp(-w / p["us_decay"]))  # average of exp(-t/d) over the window
            k_est = max(excess, 0.0) / mean_bump
            p = {**p, "us_k": (1 - p["us_est"]) * p["us_k"] + p["us_est"] * k_est}
        STATE["us_k"] = p["us_k"]
    if p["us_k"] > 0:
        fac = fac * us_factor(t0, steps, n, p)
    sc = p.get("scale_" + asset_of(p), p["scale"])
    if p["dow_scale"]:
        sc = sc * p["dow_scale"].get(str(t0.dayofweek), 1.0)
    var = level * fac * n * sc ** 2
    if p["adapt"] == "emp":
        # empirical forecast errors on the context: forecast at tau (same formula, deseasonalized)
        # vs realized deseasonalized mean over (tau, tau+H]
        H = time_length // 60
        ew = s.ewm(halflife=p["hl_short"]).mean().to_numpy()
        roll_long = pd.Series(d2).rolling(long_n, min_periods=1440).mean().to_numpy()
        cs = np.concatenate([[0.0], np.cumsum(d2)])
        w = np.exp(-np.arange(H) / p["tau"])
        frac = w.mean()
        idx = np.arange(max(1440, long_n // 2), len(d2) - H, 60)
        if len(idx) >= 50:
            fc = roll_long[idx] + (ew[idx] - roll_long[idx]) * frac
            real = (cs[idx + H] - cs[idx]) / H
            lr = np.log(np.maximum(real, 1e-14) / np.maximum(fc, 1e-14))
            STATE["emp"] = lr[np.isfinite(lr)]
        else:
            STATE["emp"] = None
    # state for adaptive vol-of-vol (read by simulate)
    STATE["ratio"] = short / long if long > 0 else 1.0
    nd = int(p["vov_days"])
    daily = [d2[len(d2) - (i + 1) * 1440: len(d2) - i * 1440].mean() for i in range(nd) if len(d2) >= (i + 1) * 1440]
    STATE["vov"] = float(np.std(np.log(np.maximum(daily, 1e-14)))) if len(daily) >= 3 else None
    return np.sqrt(var), last


def simulate(asset, start_time, time_increment=300, time_length=86_400, num_simulations=1000, context_prices=None):
    sd, last = vol_profile(context_prices, start_time, time_increment, time_length, {**P, "_asset": asset})
    rng = _rng(asset, start_time)
    steps = sd.shape[-1]
    if P["mix_w"] > 0 and P["mix"]:
        # ensemble with a second vol forecast (same model, other parameters)
        sd2, _ = vol_profile(context_prices, start_time, time_increment, time_length, {**P, **P["mix"], "_asset": asset})
        if P["mix_mode"] == "var":
            sd = np.sqrt((1 - P["mix_w"]) * sd ** 2 + P["mix_w"] * sd2 ** 2)
        elif P["mix_mode"] == "log":
            sd = np.exp((1 - P["mix_w"]) * np.log(sd) + P["mix_w"] * np.log(sd2))
        else:  # mixture of distributions: a share mix_w of the paths follows the second forecast
            k = int(round(P["mix_w"] * num_simulations))
            sd = np.vstack([np.repeat(sd[None, :], num_simulations - k, 0), np.repeat(sd2[None, :], k, 0)])
    if P["nu"] and P["nu"] > 2:
        z = rng.standard_t(P["nu"], size=(num_simulations, steps)) * np.sqrt((P["nu"] - 2) / P["nu"])
    else:
        z = rng.standard_normal((num_simulations, steps))
    eta = eta_of(P) if P["adapt"] not in ("none", "emp") else P["eta"]
    if P["adapt"] == "emp" and STATE.get("emp") is not None:
        lr = STATE["emp"]
        lr = (lr - lr.mean()) * P["emp_scale"]  # centered log variance ratios; level kept by `scale`
        draw = rng.choice(lr, size=(num_simulations, 1))
        mult = np.sqrt(np.exp(draw) / np.mean(np.exp(lr)))
        eta = 0.0
    if eta > 0:
        if P["strat"]:
            # stratified vol multipliers: one draw per quantile slice, randomly assigned to paths
            from scipy.stats import norm
            zq = norm.ppf((np.arange(num_simulations) + rng.random(num_simulations)) / num_simulations)
            zz = rng.permutation(zq)[:, None]
        else:
            zz = rng.standard_normal((num_simulations, 1))
        mult = np.exp(eta * zz - eta ** 2 / 2)
    elif not (P["adapt"] == "emp" and STATE.get("emp") is not None):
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
    if P["anti"]:
        # antithetic innovations: path i and path i + N/2 share |z| with opposite signs (zero-drift symmetry)
        h = num_simulations // 2
        z[h: 2 * h] = -z[:h]
    sdm = sd if sd.ndim == 2 else sd[None, :]
    if P["sig_step"] > 0:
        ss = P["sig_step"]
        mult = mult * np.exp(ss * rng.standard_normal((num_simulations, steps)) - ss ** 2 / 2)
    inc = z * sdm * mult
    if P["eta_tot"] != 1.0:
        # secant projection: rescale the cumulative move by eta_tot, spread over steps by variance weight
        v = np.broadcast_to(sdm ** 2, inc.shape)
        wgt = v / v.sum(axis=1, keepdims=True)
        inc = inc + (P["eta_tot"] - 1) * wgt * inc.sum(axis=1, keepdims=True)
    inc -= 0.5 * (sdm * mult) ** 2  # martingale in price
    paths = last * np.exp(np.concatenate([np.zeros((num_simulations, 1)), np.cumsum(inc, axis=1)], axis=1))
    return (start_time, time_increment, *[p.tolist() for p in paths])
