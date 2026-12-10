"""Fine-tune Chronos-2 on crypto returns (experiment 2). Runs on a GPU (Kaggle, Lium) or, slowly, on CPU.

    pip install "chronos-forecasting>=3" pandas pyarrow requests peft
    python finetune_chronos.py --freq 1min --horizon 60 --steps 3000 --out ft-1h          # crypto-1h
    python finetune_chronos.py --freq 5min --horizon 288 --steps 3000 --out ft-24h        # crypto-24h

Data: Binance spot 1-minute klines from the public archive (data.binance.vision), no key needed.
The series are log returns in basis points at --freq. Training uses months --from .. --to; the last
training month is also held out as validation. --to must stay BEFORE the judge's dev window
(dev starts 2026-11-03): the default 2026-10 keeps the evaluation honest.

Output: --out/finetuned-ckpt (a Chronos-2 pipeline directory, loadable with
BaseChronosPipeline.from_pretrained) and --out/train_info.json (data range, settings, losses).
"""
from __future__ import annotations

import argparse
import io
import json
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ARCHIVE = "https://data.binance.vision/data/spot/monthly/klines/{sym}/1m/{sym}-1m-{ym}.zip"


def month_closes(sym: str, ym: str, cache: Path) -> pd.Series:
    f = cache / f"{sym}-{ym}.parquet"
    if f.exists():
        return pd.read_parquet(f)["close"]
    r = requests.get(ARCHIVE.format(sym=sym, ym=ym), timeout=120)
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        raw = pd.read_csv(z.open(z.namelist()[0]), header=None, usecols=[0, 4], names=["t", "close"])
    unit = "us" if raw.t.iloc[0] > 1e14 else "ms"  # Binance switched to microseconds in 2025
    s = pd.Series(raw.close.to_numpy(float), index=pd.to_datetime(raw.t, unit=unit, utc=True), name="close")
    s.to_frame().to_parquet(f)
    return s


def returns_bp(closes: pd.Series, freq: str) -> np.ndarray:
    c = closes.resample(freq, label="right", closed="right").last().ffill() if freq != "1min" else closes
    return (np.log(c).diff().dropna().to_numpy() * 1e4).astype(np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="amazon/chronos-2")
    ap.add_argument("--assets", default="BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT")
    ap.add_argument("--from", dest="start", default="2024-01")
    ap.add_argument("--to", dest="end", default="2026-10")
    ap.add_argument("--freq", default="1min")
    ap.add_argument("--horizon", type=int, default=60)
    ap.add_argument("--context", type=int, default=2048)
    ap.add_argument("--steps", type=int, default=3000)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-5)
    ap.add_argument("--mode", choices=["full", "lora"], default="full")
    ap.add_argument("--chunk-days", type=int, default=30, help="series length given to the trainer")
    ap.add_argument("--cache", default="binance_cache")
    ap.add_argument("--out", default="ft-out")
    a = ap.parse_args()
    if a.end >= "2026-11":
        raise SystemExit("--to must end before the dev window (2026-11-03)")

    import torch
    from chronos import BaseChronosPipeline

    cache = Path(a.cache)
    cache.mkdir(exist_ok=True)
    months = [str(p) for p in pd.period_range(a.start, a.end, freq="M")]
    train, val = [], []
    for sym in a.assets.split(","):
        for ym in months:
            try:
                c = month_closes(sym, ym, cache)
            except requests.HTTPError as e:
                print(f"skip {sym} {ym}: {e}")
                continue
            r = returns_bp(c, a.freq)
            per_day = int(pd.Timedelta("1D") / pd.Timedelta(a.freq))
            step = a.chunk_days * per_day
            chunks = [r[i:i + step] for i in range(0, len(r), step) if len(r[i:i + step]) > a.context + a.horizon]
            (val if ym == a.end else train).extend(chunks)
        print(f"{sym}: {len(train)} train chunks, {len(val)} val chunks so far", flush=True)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    pipe = BaseChronosPipeline.from_pretrained(a.model, device_map=device)
    t0 = time.time()
    ft = pipe.fit(train, prediction_length=a.horizon, validation_inputs=val or None, finetune_mode=a.mode,
                  context_length=a.context, learning_rate=a.lr, num_steps=a.steps, batch_size=a.batch,
                  output_dir=a.out)
    out = Path(a.out)
    info = dict(model=a.model, assets=a.assets, months=[months[0], months[-1]], freq=a.freq, horizon=a.horizon,
                context=a.context, steps=a.steps, batch=a.batch, lr=a.lr, mode=a.mode, device=device,
                train_chunks=len(train), val_chunks=len(val), minutes=round((time.time() - t0) / 60, 1))
    (out / "train_info.json").write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=2))
    print("saved in", out / "finetuned-ckpt", [p.name for p in (out / "finetuned-ckpt").glob("*")] if (out / "finetuned-ckpt").exists() else "")


if __name__ == "__main__":
    main()
