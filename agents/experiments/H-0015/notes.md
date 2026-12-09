# H-0015 : bosses de variance récurrentes à 9:30 et 10:00 heure de New York

Base H-0014. Les jours ouvrés, on multiplie la variance par 1 + us_k·exp(−minutes depuis / us_decay) après 9:30 ET (ouverture NYSE) et 10:00 ET (ISM, JOLTS, confiance… absents du calendrier FRED).
- 24h : us_k = 0.5, us_decay = 60.
- 1h : us_k = 1.5, us_decay = 15, avec le mélange 75/25 de H-0014.

## Diagnostic qui a mené à l'idée
- 1h : 5 % des prompts portent 84 % de l'écart à la médiane. Sur 42 % des prompts, on bat déjà la médiane.
- Les pires prompts ont un saut d'une minute de 5 à 18 sd, souvent juste après 9:30 ou 10:00 ET (14:00 UTC en octobre, 15:00 UTC après le passage à l'heure d'hiver).
- Rien dans le contexte ne prédit l'erreur de niveau en 1h (volume, trade_count, 5–15 dernières minutes, range) : R² 0.02. Même constat en 24h : R² 0.11, et l'usage de ce signal n'a rien donné.
- La vol CRPS (blocs) pèse environ 1 % du total. Les intervalles 1 et 2 min pèsent 44 % de la CRPS prix.

## Recherche (2026-10-06 → 11-17)
- **1h** (every=6) :
  - H-0014 sans us : 35.85 → us (510,570,600 ; k = 1 ; d = 15) : 34.89 ;
  - avec le mélange : 34.25 ;
  - 570,600 avec k = 1.5 : 33.98 (rang 229).
  - Par heure seule (every=12, base 36.26) : 8:30 = 36.34, 9:30 = 35.68, 10:00 = 35.81.
- **24h** (every=3) : base H-0012 70.90 (rang 55). Zone robuste k ∈ [0.3, 1], d ∈ [30, 60] → 67.0–69.2.
  - (0.5, 60) : 67.02 (rang 9). Sans la période du krach (→ 11-09) : 61.72 → 58.45.
  - (1, 120) : 72.88 ; (2, 30) : 74.35. Trop de variance dégrade.
- Essais sans gain : profil d'intraday en heure de New York (bucket 5/10/15/30), Student-t plus épaisse (nu 2.6–5), niveau long géométrique ou médian, vol stochastique intra-trajectoire en 24h, tau 120–720.

## Dev officiel
**2.653** (verdict improved). Meilleur résultat jusqu'ici (H-0011 1.431, H-0012 1.307).
- 24h : rang 152 (contre 211), reward_vs_top 0.0085.
- 1h : rang 238 (contre 242), reward_vs_top 0.0446.

## Holdout (lancé par la session principale en rôle orchestrateur, sur demande de l'humain, 2026-12-09)
Fenêtre 2026-11-24 → 11-27 (3 jours, jamais utilisée pour le réglage). Score **11.067**, contre 0.011 pour la baseline H-0001.
- 24h : rang final 232, reward_vs_top 0.0824, rang moyen sur les rounds 115.4/257 (meilleur 2).
- 1h : rang final 230, reward_vs_top 0.1389, rang moyen sur les rounds 216.1 (meilleur 27).

Le rang moyen par round en 24h (115) est au-dessus de la médiane du field (~128).
Le rang final est plus mauvais parce que la moyenne lissée sur 10 jours (24h) et 5 jours (1h) remonte avant le début de la fenêtre de 3 jours. Sur ces jours, le candidat n'a pas de prédiction et est pénalisé. Ça vaut aussi pour la baseline.
