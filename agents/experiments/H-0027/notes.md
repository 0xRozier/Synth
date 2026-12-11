# H-0027 — com-equ-24h: argon share 0.7

Base: H-0023. Only change: com-equ assets take 70 % of their paths from argon (crypto stays at 40 %).

## Per-asset grid (research, field scores, 2026-10-10 → 11-03, every 2, base = H-0023 com-equ settings)
Mean CRPS (rank of the mean score). Lower is better.

| asset | base (argon 0.4) | scale 0.85 | scale 1.15 | argon 0 | argon 0.7 | eta 0.2 | eta 0.5 |
|---|---|---|---|---|---|---|---|
| XAU | 21.18 (63) | 22.78 | 23.36 | 31.92 | **17.82 (51)** | 21.71 | 21.08 |
| SP500 | 14.50 (67) | 16.60 | 14.91 | 17.98 | **14.10 (64)** | 14.76 | 14.59 |
| WTIOIL | 48.84 (161) | 51.01 | 55.84 | 59.03 | **47.32 (154)** | 50.09 | 48.65 |
| NVDAX | 36.37 (44) | 45.77 | **34.10** | 47.11 | 34.49 (22) | 35.83 | 38.23 |
| GOOGLX | 58.78 (95) | 68.37 | **55.99** | 67.98 | 67.73 | 58.52 | 60.29 |
| TSLAX | 75.38 (71) | 79.54 | 79.97 | 126.0 | **65.94 (1)** | 76.91 | 74.85 |
| AAPLX | 31.68 (40) | 33.84 | 33.89 | 37.92 | 35.09 | 32.41 | **31.43** |
| SPCX | 78.48 (1) | 86.14 | 82.88 | 117.04 | **76.86 (1)** | 79.13 | 79.55 |

Argon 0.7 wins on 6 of 8 assets; one global parameter chosen over per-asset picks to limit overfitting.
Fresh-window check (2026-11-27 → 12-08) impossible: the com-equ price source has no minutes from 11-28 to 12-07.
Confirmation = the 3-week dev (not used by this grid).

## Dev, 3 weeks (2026-11-03 → 11-24) — rejected
Score 11.111 vs 11.661 for H-0023 (verdict no_gain). Crypto unchanged. com-equ-24h: final rank 233 (H-0023: 179),
mean rank per round 237.4 (213.7), reward vs top 0.0016 (0.0181). Per asset (mean rank per round):
XAU 153, SP500 230, WTIOIL 201, NVDAX 234, GOOGLX 232, TSLAX 242, AAPLX 234, SPCX 239 — worse on all 8.
The research grid and the dev disagree completely for com-equ: research ranks (rank of the mean score,
2026-10-10 → 11-03) sit at 1–160, dev per-round ranks at 180–240. To investigate before any new com-equ tuning.

## Diagnosis: research metric vs judge (2026-12-11)
quick_eval now also reports `round_rank` (mean rank per prompt among the field, 1 = best). H-0023 com-equ, weekly,
rank of the mean score / mean rank per round:
10-13→10-20 195/142.6 ; 10-20→10-27 **2**/121.3 ; 10-27→11-03 67/127.1 ; 11-03→11-10 224/147.1 ;
11-10→11-17 225/140.5 ; 11-17→11-24 208/~153.
The rank of the mean swings 2 ↔ 225 from week to week (a few earnings/large-move days dominate the mean), while
the per-round rank stays at 120–155. The per-asset grid above used the rank of the mean: it picked argon 0.7 on the
strength of a few large days, which did not carry over. From now on, tune on `round_rank`.
The judge's own per-round rank on the 3-week dev (213.7) is lower than the research per-round rank (~145) on the
same weeks: open question (likely the judge ranks the moving-average leaderboard per round, with the 10-day
cold start of a new miner at the start of the window).
