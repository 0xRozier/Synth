# H-0014 : mélange de distributions en 1h

Base H-0012. En 1h, 25 % des trajectoires suivent une prévision de vol lente (`hl_short` 240, `long_days` 7, `tau` 360). Le 24h est inchangé.

## Recherche (quick_eval 1h, 2026-10-06 → 11-17)
- every=6 : 35.85 → 35.37 (rang 238 inchangé).
- every=12 :
  - base 36.26 ;
  - mélange avec la prévision lente, part 0.2 / 0.3 / 0.5 : 35.67 / 35.68 / 36.28 ;
  - prévision lente sur 14 j (`hl_short` 480, `long_days` 14) à 0.3 : 36.09 ;
  - prévision intermédiaire (`hl_short` 120, `long_days` 4) à 0.25 : 35.71 ;
  - mélange avec une prévision rapide (`hl_short` 10, `tau` 60) à 0.3 : 36.64.
- Moyenne des variances à 0.5 : 36.43. Moyenne géométrique avec la prévision rapide : 37.26. Eta 0.4 au lieu de 0.3 : 36.46.
- 24h (base H-0012 70.90) : mélange 14 j à 0.25 : 70.95. Aucun gain.

## Dev officiel
1.054 (1h rang 242, reward_vs_top 0.0189), contre 1.307 pour H-0012 (1h 0.0240). Le 24h est identique.
Pas de gain sur dev : le gain de recherche (~1.3 %) est sous le bruit d'une semaine. Non retenu.
