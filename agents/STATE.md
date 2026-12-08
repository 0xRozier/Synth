# État courant

> Fichier mis à jour par l'orchestrateur à la fin de chaque cycle (le tableau « Meilleurs résultats » est régénéré par `agentctl status --write`).

## Meilleurs résultats
<!-- agentctl:best:start -->
| Rang | Hypothèse | Score | Verdict | Date |
|---|---|---|---|---|
| 1 | H-0011 Profil de volatilité séparé semaine / week-end (24h), réglé sur 43 jours | 1.431 | no_gain | 2026-12-08T19:38:58Z |
| 2 | H-0010 Volatilité EWMA multi-échelle + profil horaire + aléa de volatilité par trajectoire (réglé sur train) | 1.151 | improved | 2026-12-08T17:08:14Z |
| 3 | H-0001 Référence : GBM sans dérive (models/baseline_gbm) | 0 | improved | 2026-12-08T17:01:30Z |
<!-- agentctl:best:end -->

## Leader on-chain
_(Rempli par la veille : uid, part d'incentive, depuis quand, score public si disponible, date du relevé.)_

## Journal des cycles
| Date (UTC) | Rôle | Résumé |
|---|---|---|
| 2026-12-08 | mise en place | Juge synth-lib verrouillé (eval.lock 3a3ea480…). Référence H-0001 GBM : dev 0.0, holdout 0.011, dernier du champ (volatilité ~1,5× trop large). Backlog H-0002…H-0009 ouvert, priorité GARCH (H-0002) et calibration (H-0007). |
| 2026-12-08 | recherche (session) | H-0010 (EWMA multi-échelle + profil horaire + aléa de vol) : dev 1.151 (H-0001 : 0). 24h rang 234, 1h rang 242. Sur-ajustement 24h (39ᵉ sur train). En 1h, la prévision de volatilité est le goulot (un oracle serait 1ᵉʳ) ; piste : calendrier d événements (modif. eval/ à valider par l humain). |
| 2026-12-08 | humain + session | Juge modifié (accord humain) : calendrier d événements fourni via $SYNTH_BENCHMARK_CALENDAR (agents/eval/calendar/ledger.parquet, sources sans clé pour l instant). Nouveau verrou 3a65e237… ; H-0001 (0.0) et H-0010 (1.151) réévalués, scores inchangés. En attente : calendrier FRED construit par l humain. |
| 2026-12-08 | recherche (session) | Données de recherche étendues à octobre (43 j). H-0011 (profil semaine/week-end en 24h) : dev 1.431, 24h rang 202 (234 avant), 1h inchangé (242). Verdict no_gain (seuil 1.0). En 1h, toujours bloqué sur la prévision de volatilité autour des annonces : calendrier FRED attendu. |
