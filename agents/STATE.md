# État courant

> Fichier mis à jour par l'orchestrateur à la fin de chaque cycle (le tableau « Meilleurs résultats » est régénéré par `agentctl status --write`).

## Meilleurs résultats
<!-- agentctl:best:start -->
| Rang | Hypothèse | Score | Verdict | Date |
|---|---|---|---|---|
| 1 | H-0010 Volatilité EWMA multi-échelle + profil horaire + aléa de volatilité par trajectoire (réglé sur train) | 1.151 | improved | 2026-12-08T16:10:51Z |
| 2 | H-0001 Référence : GBM sans dérive (models/baseline_gbm) | 0 | improved | 2026-12-08T14:23:12Z |
<!-- agentctl:best:end -->

## Leader on-chain
_(Rempli par la veille : uid, part d'incentive, depuis quand, score public si disponible, date du relevé.)_

## Journal des cycles
| Date (UTC) | Rôle | Résumé |
|---|---|---|
| 2026-12-08 | mise en place | Juge synth-lib verrouillé (eval.lock 3a3ea480…). Référence H-0001 GBM : dev 0.0, holdout 0.011, dernier du champ (volatilité ~1,5× trop large). Backlog H-0002…H-0009 ouvert, priorité GARCH (H-0002) et calibration (H-0007). |
| 2026-12-08 | recherche (session) | H-0010 (EWMA multi-échelle + profil horaire + aléa de vol) : dev 1.151 (H-0001 : 0). 24h rang 234, 1h rang 242. Sur-ajustement 24h (39ᵉ sur train). En 1h, la prévision de volatilité est le goulot (un oracle serait 1ᵉʳ) ; piste : calendrier d événements (modif. eval/ à valider par l humain). |
