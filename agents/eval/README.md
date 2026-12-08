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
- **Compétitions** : `crypto-24h` (pas de 5 min, horizon 24 h) et `crypto-1h` (pas de 1 min, horizon 1 h).
- **Actifs** : BTC, ETH, SOL et XRP.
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
| `dev` | 2026-11-17 → 2026-11-24 | le score officiel des expériences |
| `holdout` | 2026-11-24 → 2026-11-27 | contrôle du sur-ajustement, réservé à l'orchestrateur |

## Limites connues
- **L'API publique de Synth ne publie plus les scores des autres mineurs après le 2026-11-27 à 01:00 UTC** (constaté le 2026-12-08). Les fenêtres sont donc figées avant cette date. Si l'API reprend, l'humain pourra avancer les fenêtres, puis lancer `lock-eval`.
- **HYPE et `com-equ-24h` sont exclus**, parce que Hyperliquid ne garde qu'environ 3,5 jours d'historique minute et qu'on ne peut donc pas fournir de contexte. Le candidat et les autres mineurs sont agrégés sur les mêmes 4 actifs, ce qui garde la comparaison équitable. En live, un mineur doit quand même répondre sur tous les actifs.
- **La 4ᵉ compétition** (Synth Ultra / VHFT, notée hors subnet) n'est pas rejouée, comme dans `synth-lib`.
- **Le score Monte-Carlo dépend de la graine** (fixée dans `config.json`). Un écart inférieur à environ 1 point n'est pas significatif.

## Calibrage
_(À compléter avec le résultat du modèle de référence `baseline_gbm` sur dev et holdout.)_
