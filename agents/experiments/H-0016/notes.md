# H-0016 : correctif d'alignement des événements + amplitude par type

Base H-0015.

## Changements
1. **Alignement.** Le pas j couvre les minutes (j, j+1] après t0. Une publication à la minute e tombe donc dans le pas qui *se termine* en e. H-0015 mesurait le temps depuis le milieu du pas et ratait la minute de la publication : sur le CPI du 11-10, le saut de 26.8 sd tombait sur un pas sans bosse. Correctif appliqué aux bosses calendrier et aux bosses 9:30/10:00 ET.
2. **1h : amplitude par type d'événement.** CPI et NFP ×2, PPI ×1.5, GDP, PCE et ventes au détail ×0.5, avec ev_k = 15 et ev_decay = 4 (avant : 10 et 5). C'est la hiérarchie usuelle d'impact sur les marchés. Elle n'a été calée que sur une dizaine d'événements.
3. **1h :** us_k passe de 1.5 à 2.

## Bug de l'outil de recherche corrigé
`research/quick_eval.py` utilisait une seule vue du calendrier, connue 2 jours avant le début de la fenêtre (10-04), pour 6 semaines de prompts. Seuls 3 des 10 événements macro de la fenêtre y étaient visibles : leur as_of tombait avant. Les réglages ev_* de H-0012 à H-0015 ont donc été faits presque à l'aveugle.
Maintenant, il y a une vue par jour, connue 2 jours avant ce jour. Le juge officiel n'était pas concerné : ses fenêtres font une semaine.

Avec le calendrier honnête :
- en 24h, les événements macro deviennent neutres (68.21 sans, 68.15 avec ev 2/120). Le gain de H-0012 en 24h venait des seuls événements d'octobre et était probablement du bruit ;
- les bosses 9:30/10:00 ET tiennent : 70.49 → 68.15.

## Recherche (2026-10-06 → 11-17)
- **1h, jours de publication seulement** (7 jours, every=1) :
  - sans événements : 40.87 ;
  - ancien alignement : 39.24 ;
  - nouvel alignement : 38.74 ;
  - amplitudes par type : 37.55.
- **1h, 43 jours** (every=6) : H-0015 33.73 (rang 228) → **33.24 (rang 188)**. Plateau us_k 2–3, us_decay 15–20.
- **24h** (every=3) : 68.15 (rang 32). Avec le calendrier honnête, H-0015 donnait 68.49.

## Dev officiel
**3.246**, contre 2.653 pour H-0015 (verdict no_gain, sous le seuil de +1.0). Mieux sur les deux compétitions :
- 24h : rang 152, reward_vs_top 0.0099 (contre 0.0085) ;
- 1h : rang 237, reward_vs_top 0.055 (contre 0.0446).
