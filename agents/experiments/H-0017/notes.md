# H-0017 : profil minute-de-l'heure, trajectoires antithétiques, multiplicateurs stratifiés

Base H-0016. Idées tirées du rapport public de gemini-4-argon (synthdataco/autoquant, campagne 6, meilleur champion publié, score 38.5, licence MIT). Réimplémentées ici, sans copie de code.
1. **Profil de variance par minute de l'heure** (période 60), poolé sur toutes les heures du contexte, de moyenne 1. Il sert à désaisonnaliser le passé et à projeter l'horizon. Les minutes :00–:04 et :30–:34 sont plus chaudes, :25–:29 et :55–:59 plus calmes. Dans le contexte, chaque valeur moyenne environ 500 heures, ce qui le rend stable, contrairement aux profils fins par heure testés avant.
2. **Innovations antithétiques** : la trajectoire i + N/2 est le miroir de la trajectoire i.
3. **Multiplicateurs de vol stratifiés** : un tirage par tranche 1/N de quantile, avec `statistics.NormalDist`.

## Recherche (2026-10-06 → 11-17)
- **1h** (every=6) : H-0016 33.24 → profil 60 min + désaisonnalisation du passé 32.52 → + antithétique **32.30** (rang 188 → 178).
  - Stratifié seul : 32.49. tau 60 au lieu de 180 : 33.77, rejeté.
- **24h** (every=3) : 68.15 → antithétique + stratifié 66.36 → profil seul 65.79 → les trois **63.95 (rang 2/257)**.
  - Sans la période du krach (→ 11-09) : 60.49 → 56.41.

## Dev officiel
**6.14** (verdict improved), contre 3.246 pour H-0016.
- 24h : rang 112, reward_vs_top 0.0281, rang moyen par round 146.
- 1h : rang 235, reward_vs_top 0.0947, rang moyen par round 227.

## Modèles de fondation (TimesFM, Chronos) : pas prioritaires
Dans la campagne 6 d'autoquant, gpt-6-astra a testé TimesFM-1.0-200m, Chronos-tiny et Chronos-Bolt avec un pont brownien.
- Gain d'environ 0.2 % sur les fenêtres récentes, mais échec du contrôle historique (août) : tous rejetés.
- Latence acceptable sur CPU : TimesFM ~0.18 s par prompt.
Ces modèles prédisent des quantiles de prix, alors que la CRPS de Synth dépend surtout de la calibration de la vol minute par minute.
