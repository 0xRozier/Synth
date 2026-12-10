# Juge local : Synth SN50

Ce juge **rejoue la notation du validateur** sur une fenêtre historique fixe, face aux vrais mineurs de l'époque. Il s'appuie sur le code officiel de `synth-lib` (`backtest`, `compute_combined_smoothed_scores`, formule de score de leur benchmark), épinglé dans `pyproject.toml`.

## Contrat d'un candidat
Un candidat est un dossier qui contient `modeling.py` et expose :
```python
CONTEXT_DAYS = 7          # optionnel, de 3 à 30 jours d'historique minute

def simulate(asset, start_time, time_increment=300, time_length=86_400,
             num_simulations=1000, context_prices=None):
    ...
    return (start_time, time_increment, *paths)   # num_simulations trajectoires
```
- Chaque trajectoire compte `time_length // time_increment + 1` points et commence au dernier `close` du contexte.
- `context_prices` est le DataFrame OHLCV minute des `CONTEXT_DAYS` derniers jours. Il **s'arrête avant l'émission de la question** : il n'y a pas de fuite d'information du futur, c'est garanti par le générateur de `synth-lib`.
- Le hasard doit être reproductible : dérive la graine de `os.environ["SYNTH_BENCHMARK_SEED"]` (voir `models/baseline_gbm`).
- Pas de réseau, aucune autre source de données.

## Commande
```bash
.venv/bin/python agents/eval/run.py --candidate DIR --out result.json [--split dev|holdout]
```
`agentctl evaluate <ID>` l'appelle avec `--split dev`. L'option `--split holdout` est réservée à l'orchestrateur.

## Ce qui est mesuré
- **Compétitions** : `crypto-24h` (pas de 5 min, horizon 24 h), `crypto-1h` (pas de 1 min, horizon 1 h) et `com-equ-24h` (pas de 5 min, horizon 24 h).
- **Actifs** (`config.json`, par compétition) :
  - crypto : BTC, ETH, SOL, XRP, HYPE ;
  - com-equ : XAU, SP500, WTIOIL, NVDAX, GOOGLX, TSLAX, AAPLX, SPCX.
- **Prix des actifs Hyperliquid** (HYPE et tout com-equ) : Hyperliquid ne garde qu'environ 3,5 jours de minutes. `hl_history.py` reconstruit leur historique à partir des chemins réalisés que l'API Synth archive pour chaque question notée :
  - HYPE : à la minute, à partir des chemins `crypto-1h` ;
  - com-equ : toutes les 5 minutes seulement, à partir des chemins `com-equ-24h`. Les 4 autres minutes sont à NaN dans `context_prices`. En live, le mineur a toutes les minutes : le contexte du juge est plus grossier, et un candidat doit savoir lire des clôtures espacées (pondérer chaque rendement par son écart en minutes).
  - Ces actifs sont notés contre ces mêmes chemins réalisés, c'est-à-dire la vérité du validateur. BTC, ETH, SOL et XRP restent notés contre les prix Binance locaux, comme avant.
- **Questions** : on génère aux heures exactes où le validateur a posé ses questions, avec 1 000 trajectoires (comme le validateur). On démarre un horizon avant la fenêtre, pour que le candidat ne soit pas traité comme un mineur arrivé en retard.
- **Score** :
  ```
  score = 100 × moyenne sur les compétitions de min(1, récompense du candidat ÷ récompense du meilleur autre mineur)
  ```
  - 0 signifie qu'il n'aurait rien gagné.
  - 100 signifie qu'il égale ou bat le meilleur mineur partout.
  - Le score est volontairement concentré sur le haut du classement, comme les paiements réels (softmax).
- **Métriques secondaires**, dans `metrics.per_competition` : rang final et taille du field, rang moyen sur les rounds, CRPS moyen et rang par actif. Ce sont elles qui montrent la progression quand le score reste à 0.

## Fenêtres (`config.json`)
| Split | Fenêtre (UTC) | Usage |
|---|---|---|
| `dev` | 2026-11-03 → 2026-11-24 (3 semaines) | le score officiel des expériences |
| `holdout` | 2026-11-24 → 2026-11-27 | contrôle du sur-ajustement, réservé à l'orchestrateur |

## Limites connues
- **Dev allongé à 3 semaines le 2026-12-10** (avant : 2026-11-17 → 11-24), à la demande de l'humain : une semaine était trop bruitée
  (H-0025 gagnait en recherche et perdait en dev). Prompts crypto-1h tous les 20 min au lieu de 10 pour tenir dans la limite de temps.
  - La recherche (research/quick_eval.py) doit désormais s'arrêter au 2026-11-03.
  - Les candidats antérieurs ont été réglés sur une recherche allant jusqu'au 2026-11-17 : 2 des 3 semaines de dev leur sont un peu flatteuses. Le biais est le même pour tous, la comparaison entre eux reste valable.
  - Les scores dev d'avant cette date ne sont pas comparables aux nouveaux.
- **L'API publique de Synth ne publie plus les scores des autres mineurs après le 2026-11-27 à 01:00 UTC** (constaté le 2026-12-08). Les fenêtres sont donc figées avant cette date. Si l'API reprend, l'humain pourra avancer les fenêtres, puis lancer `lock-eval`.
- **HYPE et `com-equ-24h` ajoutés le 2026-12-10**, à la demande de l'humain. Les scores obtenus avant cette date (sur 2 compétitions et 4 actifs) ne sont pas comparables aux nouveaux.
- **Contexte com-equ à 5 minutes**, voir plus haut. Les volumes et le nombre de trades de ces actifs sont à NaN.
- **La 4ᵉ compétition** (Synth Ultra / VHFT, notée hors subnet) n'est pas rejouée, comme dans `synth-lib`.
- **Le score Monte-Carlo dépend de la graine** (fixée dans `config.json`). Un écart inférieur à environ 1 point n'est pas significatif.

## Calendrier d'événements
Le juge fournit au candidat, comme le harnais officiel de synth-lib, le calendrier des annonces programmées.
- **Où :** la variable `$SYNTH_BENCHMARK_CALENDAR` pointe vers un parquet. Colonnes : `time_utc`, `event`, `scope`, `detail`, `source`.
- **Ce qu'il contient :** la vue `known_at`, figée 2 jours avant la fenêtre. Seules y figurent les dates déjà publiques ; aucun résultat d'annonce n'y est inclus.
- **Pour l'actif courant :** filtre avec `synth_lib.preparation.event_calendar.events.concerns(view, asset)`. Les annonces macro ont le scope `all`.
- **Construction :** le fichier `calendar/ledger.parquet` est versionné avec le juge.
  - L'humain le reconstruit avec `agents/eval/build_calendar.py`.
  - Avec `FRED_API_KEY`, il contient CPI, NFP, PPI, PCE, ventes au détail et PIB. Sans cette clé : seulement FOMC, NYSE et EIA.
  - Après chaque reconstruction, relancer `agentctl lock-eval`.
- **Absence :** un candidat doit fonctionner sans calendrier (variable absente ou vue vide).

## Calibrage
Modèle de référence `models/baseline_gbm` (2026-12-08, seed 20261208), environ 7 min par split une fois les données en cache.

| Split | Score | crypto-24h (rang / champ) | crypto-1h (rang / champ) | CRPS moyen 24h BTC / ETH / SOL / XRP | CRPS moyen 1h BTC / ETH / SOL / XRP |
|---|---|---|---|---|---|
| dev | 0.0 | 257 / 257 | 257 / 257 | 5061 / 5905 / 6232 / 5969 | 1113 / 1316 / 1396 / 1348 |
| holdout | 0.011 | 256 / 257 | 257 / 257 | 5029 / 5566 / 6262 / 5920 | 1027 / 1135 / 1248 / 1155 |

Vérifications faites sur ce résultat (BTC crypto-1h, dev) :
- Le CRPS du candidat est calculé avec le terme de volatilité, comme pour le champ depuis le 2026-09-22.
  - `vol_crps` et `prompt_score` valent NaN pour le candidat : c'est attendu.
  - La colonne utilisée pour le classement est `new_prompt_scores`.
- Score normalisé moyen par prompt : 81,4 pour le candidat. Dans le champ, la médiane par mineur est à 41,5, le 90ᵉ centile à 46,5 et le pire mineur à 67,5. La dernière place est donc réelle, pas un artefact.
- Sur un prompt médian, 94 % du champ a un CRPS plus bas que le candidat. Sur 10 % des prompts, le candidat est dans le haut du champ.
- Cause principale : la volatilité sur 7 jours, sans pondération, est trop large d'environ 1,5× sur 24 h (BTC : 3,5 % modélisé contre 2,3 % réalisé sur le holdout).
- Le champ est très serré. Une volatilité bien calibrée et réactive est la première marche à franchir.

Bruit : la graine est fixe, donc deux lancements du même candidat donnent le même score. La variance due à la graine n'a pas encore été mesurée. Avec 1 000 trajectoires, elle devrait être faible sur le CRPS moyen. En attendant de la mesurer, ne tiens pas pour significatif un écart de quelques places de rang.

## Cache des prédictions

Les prédictions d'un candidat sont gardées dans `data/work/cand_<clé>_<split>/` et réutilisées.
La clé couvre tous les fichiers du candidat (pas seulement `modeling.py`, qui peut charger des modules
voisins) et le ledger du calendrier. Avant le 2026-12-10 elle ne couvrait que `modeling.py` :
H-0023 avait alors d'abord reçu les prédictions de H-0021.
