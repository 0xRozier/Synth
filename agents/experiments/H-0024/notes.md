# H-0024 — modèles de fondation (Chronos-2, Chronos-3) : expériences 1 et 4

Recherche seulement (quick_eval, crypto-24h, fenêtre 2026-10-06 → 11-17, plus bas = mieux). Aucun candidat évalué sur dev.

## Installation et coût
torch 2.15 CPU, chronos-forecasting 3.0.0, simons-forecasting 0.1.4 installés dans .venv (sans conflit ;
fichiers du juge inchangés, check-eval OK). Latence CPU (2 threads, contexte 2048, 288 pas) :
chronos-3-mini 0.2 s, chronos-3-small 0.9 s, chronos-2 0.7 s ; chargement ~5 s une fois. La latence n'est pas un frein.

Vérifié sur Hugging Face (2026-12-10) : chronos-3 (mini 93 Mo … base 947 Mo, Apache-2.0, publié le 2026-12-04) ;
chronos-2 (Apache-2.0) ; « chronos-2-synth » = Chronos-2 entraîné uniquement sur données synthétiques, sans
lien avec le subnet Synth ; Simons-297M (1,2 Go, code Apache-2.0, poids OpenMDW-1.1) ; TimesFM-3 : poids
accessibles seulement après connexion Hugging Face.

## Expérience 1 — zero-shot (research/models/fm_paths.py)
Le modèle lit les 2048 derniers rendements 5 min (pb) et donne des quantiles par pas ; chaque chemin tire chaque pas
indépendamment. BTC/ETH/SOL/XRP, 1 prompt sur 3 : chronos-2 195.4, chronos-3-small 217.0 (H-0017 seul : 63.95).
1 prompt sur 6, chronos-2 sans dérive : échelle 1.0 → 177.9, 0.7 → 188.2, 0.5 → 306.5, 1.4 → 353.8.
BTC+ETH, 1 sur 12 : 155.4 (H-0017 : 60.5) ; pire sur 76 % des prompts ; recentrer la moyenne : 158.5.
Cause : quantiles asymétriques → dérive de la moyenne des chemins (−243 pb sur 24 h sur ETH 11-15 avec médiane nulle),
et écart qui grandit trop avec l'horizon (958 pb contre 461 pour H-0017). Cohérent avec le rapport TimesFM-3 de Synth
(zero-shot 224e/257).

## Expérience 4 — hybride : nos chemins, niveau de volatilité du modèle de fondation (research/models/fm_hybrid.py)
Incréments de H-0017 multipliés par (V_fm / V_nous)^(w/2), borné à [0.7, 1.4]. BTC+ETH, 1 prompt sur 12, base 60.54 :
- V_fm depuis les quantiles des rendements : chronos-2 w0.3 63.75, w0.6 75.31 ; chronos-3-mini w0.5 69.28 ; chronos-3-small w0.5 69.42.
- V_fm depuis une prévision de la log-variance réalisée horaire (720 h de contexte) : chronos-2 w0.3 61.76, w0.6 67.21 ;
  chronos-3-small 152.04 aux deux poids (facteur bloqué à la borne : queues extrêmes 0.001/0.999 qui explosent dans E[exp]).

## Conclusion
Sans entraînement, ni Chronos-2 ni Chronos-3 n'apportent d'information de volatilité au-delà de notre estimateur :
plus on leur fait confiance, plus le score se dégrade. Simons-297M pas encore testé. Le fine-tuning (expérience 2)
demande un GPU, absent du conteneur.

## Simons-297M (même protocole hybride, BTC+ETH, 1 prompt sur 12, base 60.54)
Chargement 15 s, 0.5 s par prévision, 9 quantiles (0.1 … 0.9). Niveau depuis les rendements, w 0.3 : 73.46.
Niveau depuis la log-variance réalisée horaire, w 0.3 : 61.65. Pas de gain non plus.

## 2026-12-11 — Chronos-2 fine-tuned on Kaggle (crypto-1h), hybrid test

Checkpoint: HF Rozierdotexe/ft-1h-ckp (safetensors only), trained on Binance 1-min returns 2024-01 → 2026-09,
3000 steps, full fine-tune. Kaggle summary on October 2026: CRPS +1.66 %, var_log_sd 0.757 → 0.622
(our H-0017: 0.641), var_log_bias +0.14 (too narrow).

Research only, NOFIELD, fresh window 2026-11-27 → 12-08, crypto-1h, every 3, base = blend3 (H-0017 + 40 % argon),
fm_hybrid FM_TARGET=returns. geo-mean CRPS (lower is better):

| setting | CRPS |
|---|---|
| base (w=0) | 1485.91 |
| w=0.3 / 0.5 / 0.7 | 1484.71 / 1485.19 / 1486.45 |
| w=0.5, variance ×1.15 (bias fix) | **1483.35** (−0.17 %) |
| w=1.0, variance ×1.15 | 1484.72 |
| control: constant ×1.035 widening, no model signal | 1485.36 |

Signal from the fine-tuned model alone: −0.13 % vs the control. Within noise, and not worth shipping a 478 MB
model plus torch in the miner. 24h fine-tune not tested (its var_log_sd 0.60 is worse than ours, 0.50).
Verdict: abandoned unless a larger model / longer fine-tune (Lium) changes the picture.
