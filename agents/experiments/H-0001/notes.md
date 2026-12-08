# H-0001 : référence GBM sans dérive

Candidat : copie exacte de `models/baseline_gbm/modeling.py`.

## Résultats (eval.lock 3a3ea480…)
- dev : score 0.0. Dernier dans les deux compétitions (257/257).
- holdout : score 0.011. crypto-24h 256/257, crypto-1h 257/257.
- Détails : `agents/eval/README.md`, section « Calibrage ».

## Enseignements
- La volatilité est calculée sur 7 jours, sans pondération, à partir des rendements de 1 minute. Elle est environ 1,5× trop large sur 24 h, car la semaine de contexte était plus agitée que la période notée.
  - BTC : 3,5 % modélisé contre 2,3 % réalisé.
- Le std des rendements 1 min, 5 min et 60 min, ramené à la minute, est très proche (BTC 0,00093 / 0,00101 / 0,00103). Il y a donc peu de bruit de microstructure : le pas de 1 min convient pour estimer la volatilité.
- Sur la majorité des prompts, le candidat est au-delà du 90ᵉ centile du champ. Sur 10 % des prompts, il est dans le haut du classement, ce qui pointe un problème de calibration, pas de forme.
- Le champ est très serré : en crypto-1h, la médiane par mineur est à 41,5, le pire mineur à 67,5 et le candidat à 81,4. Une volatilité réactive (EWMA ou GARCH) et calibrée est la priorité : H-0002, H-0007.

## Incident
La première évaluation a échoué (`ModuleNotFoundError: synth`), parce que `agentctl` lançait le juge avec le Python système au lieu de `.venv`. `agentctl` a été corrigé pendant la mise en place, et le résultat d'erreur remplacé par la réévaluation.
