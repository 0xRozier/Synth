# H-0012 : calendrier d'événements dans la vol

Base H-0011. On multiplie la variance par 1 + ev_k·exp(−minutes depuis l'événement / ev_decay) après chaque événement du calendrier qui concerne l'actif (FRED, FOMC).
- 24h : ev_k = 2, ev_decay = 120.
- 1h : ev_k = 10, ev_decay = 5.

## Recherche (quick_eval, 2026-10-06 → 11-17)
- **24h** : 72.93 → 70.90 (rang 125 → 55). Sans la période du krach (10-06 → 11-09) : 64.23 → 61.72, rang 194 → 158.
  - Plateau ev_decay 60–120 : (1, 60) 71.79 ; (2, 60) 71.31 ; (4, 60) 71.17 ; (4, 120) 71.87 ; (2, 240) 72.1 ; (10, 5) 72.39.
- **1h, jours avec publication seulement** (7 jours, every=1) : 43.68 → 41.93 (10, 5).
  - Plateau : (20, 3) 41.63 ; (40, 3) 41.96 ; (2, 30) 43.29.
  - Sur 43 jours (every=6) : 35.99 → 35.85, rang 239 → 238. Il y a trop peu d'événements pour que ça pèse.

## Dev officiel
1.307 (24h rang 211, 1h rang 242), contre 1.431 pour H-0011 (24h rang 202).
Pas de gain sur dev. La semaine dev (11-17 → 11-24) ne contient qu'une publication (RETAIL_SALES le 11-17) ; l'écart vient du bruit sur une seule semaine.
À garder comme composant, et à réévaluer sur une période plus longue.
