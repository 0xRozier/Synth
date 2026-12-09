# Information inter-actifs en 1h (recherche seule)

Contexte : le contrat du juge (`context_prices`) ne passe que l'actif demandé.
Pour mesurer le potentiel avant de proposer un changement de juge, `research/quick_eval.py` peut passer les contextes des autres actifs (`XASSET=BTC,ETH,SOL,XRP`). Ils sont coupés au même instant par le même `context_slice`, donc sans lookahead. Le modèle les lit via `param_vol.CROSS`.

Base H-0012 1h, fenêtre 2026-10-06 → 11-17, every=12 : 36.26 (rang 236).

| Variante | Score |
|---|---|
| log(court/long) = (1−xw)·propre + xw·moyenne des autres, xw = 0.3 / 0.6 / 1.0 | 36.18 / 36.52 / 37.58 |
| idem avec la vol très récente des autres (demi-vie 5 ou 15 min), xw = 0.2 | 36.40 / 36.33 |
| x_hl = 15, xw = 0.4 | 36.70 |
| xw = 0.15, hl_short = 60 | 36.19 |

Lead-lag des rendements (minutes, 60 480 points) :
- corr(BTC à t, autre à t+lag) entre −0.025 et +0.012 pour lag = 1, 2, 3, 5 ;
- mouvement BTC sur les 15 dernières minutes → mouvement de l'autre actif sur les 60 minutes suivantes (2 min d'écart) : |corr| ≤ 0.014, pas mieux que le propre passé de l'actif.

Conclusion : aucun gain, ni sur le niveau de vol ni sur la direction. Ça ne justifie pas de changer le contrat du juge.
