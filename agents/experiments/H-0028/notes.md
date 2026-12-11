# H-0028 — com-equ: winsorize variance samples at the 99.9th percentile (was 99.5th)

Base: H-0023. Only change: equ_model clip_q 0.995 → 0.999.

## Why
Per-prompt dev dump (H-0023, 11-03 → 11-24): on equities we are ~20 % above the field median on almost every prompt
(median ratio 1.14–1.25; XAU 0.95). Equity 5-min variance rose 3–10× in November, nights and weekends included.
Diagnostic on 11-03 → 11-10 (part of dev): scale ×1.4 → 129.0 to 117.4, i.e. we are too narrow.

## Research (7 equities, every 2; mean capped score / rank of the mean / mean rank per round)
| variant | 10-13 → 11-03 (tuning) | 11-03 → 11-10 (diagnostic, inside dev) |
|---|---|---|
| H-0023 settings | 52.18 / 2 / 114.6 | 117.05 / 225 / 150.2 |
| clip 0.9995 | 52.60 / 2 / 116.5 | 111.64 / 223 / 146.4 |
| **clip 0.999** | **52.37 / 2 / 115.8** | **111.94 / 223 / 146.7** |
| clip 1.0 (none) | 54.44 / 22 / 122.4 | 118.70 / 232 / 157.0 |
| long_days 5 / 10 | 53.23 / 52.92 | 115.49 / 117.49 |
| hl_short 60 / 720 | 54.74 / 52.60 | 114.82 / 121.65 |
| tau 360 / 4320 | 55.27 / 52.81 | 129.95 / 116.00 |
| recency-weighted profile, half-life 3 / 7 days | 58.80 / 55.24 | 133.97 / 126.47 |

Caveat: the 11-03 → 11-10 diagnostic week is part of the 3-week dev, so the dev check of H-0028 is not fully clean.
Public campaign-6 champions alone on com-equ (10-27 → 11-03): argon 212 / 150, opus-5-5 233 / 157, astra 236 / 158,
muse-wonder 257 — all behind H-0023 (67 / 127).

## Dev result (3 weeks, 11-03 → 11-24, official judge, rerun after the disk-full failure)
Score **11.932** (H-0023: 11.661), verdict no_gain (+0.27, below the +1.0 threshold) — best dev score so far.
com-equ-24h: final rank **125** (H-0023: 179), mean round rank **202.4** (213.7), reward vs top 2.63 % (1.81 %).
Per asset (mean round rank, H-0023 → H-0028): XAU 108→107, SP500 196→187, WTIOIL 190→195, NVDAX 211→200,
GOOGLX 182→172, TSLAX 235→233, AAPLX 193→188, SPCX 229→224. Crypto unchanged.
Caveat repeated: 11-03 → 11-10 was used to pick clip 0.999, so part of this gain is in-sample.
