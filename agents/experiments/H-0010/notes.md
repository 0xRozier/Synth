# H-0010 : volatilité EWMA multi-échelle, profil horaire, aléa de volatilité par trajectoire

Candidat : `candidate/modeling.py`, généré depuis `research/models/param_vol.py`, avec des paramètres fixés par compétition.
- **crypto-24h :** nu=10, eta=0.45, hl_short=60, tau=360, long_days=7, shrink=0.3, contexte 30 j.
- **crypto-1h :** nu=7, eta=0.3, hl_short=30, tau=180, long_days=2, shrink=0.6, contexte 21 j, scale=0.9.

Réglage : recherche coordonnée sur la fenêtre **train** 2026-11-04→17 (avant dev), avec `research/quick_eval.py`.

## Résultats
| | H-0001 | H-0010 |
|---|---|---|
| Score dev officiel | 0.0 | **1.151** |
| crypto-24h, rang dev | 257 | 234 |
| crypto-1h, rang dev | 257 | 242 |
| quick_eval train 24h (score normalisé / rang) | 180 / 247 | 106.7 / 39 |
| quick_eval dev 24h | 256 / 257 | 160 / 236 |
| quick_eval train 1h | 81 / 257 | 40.4 / 240 |

`quick_eval` concorde avec le juge sur dev : rang 236 contre 234 en 24h. L'outil est fiable.

## Enseignements
1. **Sur-ajustement en 24h.** Le candidat est 39ᵉ sur train, mais 236ᵉ sur dev.
   - 13 jours de prompts 24h, c'est peu d'information indépendante.
   - Les réglages très réactifs (hl_short=60, eta=0.45) ne se généralisent pas.
   - Prochaine étape : choisir les réglages sur plusieurs sous-fenêtres et préférer les plus stables.
2. **Le plafond en 1h vient de la prévision de volatilité, pas de la forme.**
   - Un oracle (`research/models/oracle_vol.py`, **avec lookahead**, diagnostic seulement) qui connaît la volatilité réalisée de l'heure obtient 22.5 et serait 1ᵉʳ. La médiane du champ est à 32.4, H-0010 à 40.4.
   - 10 % des prompts expliquent tout l'écart. Sur les 2 % pires, la volatilité est sous-estimée environ de moitié.
   - Ces prompts tombent autour de 13 h–14 h 30 UTC, à :00–:09 et :30–:34 : ce sont des événements US programmés.
3. **Pistes 1h testées sans gain** (train, score normalisé ; H-0010 = 40.4) :
   - estimateur Garman-Klass : 42.7 ;
   - bipower : 40.7 ;
   - écrêtage des sauts : 50 à 89 ;
   - demi-vie de 10 à 15 min : 42 à 43.6 ;
   - profil par tranches de 5 min, semaine et week-end séparés : 40.3 à 49 ;
   - composante ultra-rapide : 41 à 42.5 ;
   - volatilité stochastique dans la trajectoire : 42 à 75 ;
   - plancher `max(court, long)` : 48.6 à 52.4 ;
   - aléa de volatilité asymétrique vers le haut : 40.4 ;
   - AR(1) : autocorrélation des rendements 1 min |ρ| < 0.02.
4. **Piste ouverte : le calendrier d'événements de synth-lib** (`preparation/event_calendar`, variable `SYNTH_BENCHMARK_CALENDAR`).
   - Le harnais officiel de synth-lib le fournit aux candidats. Il est daté : seules les dates déjà publiées sont visibles, donc pas de lookahead.
   - Notre juge ne le fournit pas : il faut modifier `agents/eval/`, ce qui demande l'accord de l'humain.
   - Les sources CPI, emploi, PPI, etc. (FRED) demandent une clé API gratuite. FOMC et EIA sont accessibles.

## Suite (même session) : le régime domine en 24h
- Grille de robustesse sur les deux moitiés de train (`research/robust_grid.py`) :
  - **toutes** les configurations sont environ 255ᵉ du 4 au 10/11 et environ 1ʳᵉ du 10 au 17/11 ;
  - le rang 24h dépend donc de la période, pas des paramètres.
- Jour par jour :
  - les krachs des 13 et 14/11 (BTC −4,5 % et −6,3 %) écrasent le champ : écart de −207 et −429 en notre faveur ;
  - les jours calmes après un choc (6 et 7/11) nous font perdre : nous sommes trop larges, ×1,24 et ×1,84 ;
  - les 8, 13 et 14/11, nous sommes trop étroits (×0,61 à ×0,84).
- Raccourcir la mémoire longue (1 à 3 jours) dégrade la première moitié de train.
- **Conclusion :** 13 jours de 24h ne suffisent pas à apprendre une règle de régime stable. Le bon rang sur train venait de deux jours de krach. Dev n'en contient pas.
- **Calendrier :** les sources sans clé (NYSE, FOMC, EIA) n'apportent aucun événement utile à la crypto en novembre. Il faudrait FRED (clé gratuite).
