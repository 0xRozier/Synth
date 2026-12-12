# État courant

> Fichier mis à jour par l'orchestrateur à la fin de chaque cycle (le tableau « Meilleurs résultats » est régénéré par `agentctl status --write`).

## Meilleurs résultats
<!-- agentctl:best:start -->
| Rang | Hypothèse | Score | Verdict | Date |
|---|---|---|---|---|
| 1 | H-0018 Mélange de trajectoires : 60 % H-0017, 40 % champion public gemini-4-argon (autoquant, MIT) | 6.396 | no_gain | 2026-12-09T17:52:05Z |
| 2 | H-0017 Profil minute-de-l'heure (dent de scie), trajectoires antithétiques et multiplicateurs de vol stratifiés | 6.14 | improved | 2026-12-09T16:19:05Z |
| 3 | H-0016 Correctif d'alignement des bosses d'événements (étape qui se termine à l'événement) + amplitude par type d'événement en 1h | 3.246 | no_gain | 2026-12-09T15:41:43Z |
| 4 | H-0015 Bosses de variance récurrentes à 9:30 et 10:00 heure de New York (jours ouvrés), 24h et 1h | 2.653 | improved | 2026-12-09T11:37:42Z |
| 5 | H-0012 Calendrier d'événements macro (FRED, FOMC) dans la vol : bosse de variance après chaque publication | 1.307 | improved | 2026-12-09T08:48:50Z |
| 6 | H-0014 1h : mélange de distributions, 75 % prévision courante, 25 % prévision lente (7 j) | 1.054 | no_gain | 2026-12-09T10:13:58Z |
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
- 2026-12-09 : calendrier FRED récupéré (70 événements). H-0012 (bosse de variance après les événements) : recherche 24h 72.93 → 70.90 (rang 125 → 55), dev 1.307 contre 1.431 (pas de gain, 1 seul événement dans la semaine dev). La vol-of-vol adaptative en 24h ne donne pas de gain.
- 2026-12-09 : H-0013 (information inter-actifs en 1h, recherche seule) : aucun gain (36.26 → 36.18 au mieux, lead-lag |corr| ≤ 0.025). Abandonné.
- 2026-12-09 : H-0014 (mélange 75/25 avec une prévision lente en 1h) : recherche 35.85 → 35.37, dev 1.054 contre 1.307 (H-0012). Non retenu.
- 2026-12-09 : H-0015 (bosses de variance à 9:30/10:00 ET les jours ouvrés, 24h et 1h, + mélange 1h) : dev 2.653, meilleur résultat (24h rang 152, 1h rang 238). Recherche 24h 67.02 (rang 9), 1h 33.98.
- 2026-12-09 : holdout H-0015 (11-24 → 11-27, sur demande de l'humain) : 11.067 contre 0.011 (H-0001). 24h rang moyen par round 115/257 (au-dessus de la médiane), 1h 216.
- 2026-12-09 : H-0016 (correctif d'alignement des bosses d'événements à la minute près + amplitude par type en 1h) : dev 3.246 contre 2.653 (H-0015), meilleur score mais sous le seuil de +1.0. Bug de recherche corrigé : quick_eval ne voyait que 3 des 10 événements macro (vue unique du calendrier).
- 2026-12-09 : H-0017 (profil minute-de-l'heure, antithétique, stratifié ; idées du rapport public gemini-4-argon/autoquant) : dev 6.14, meilleur résultat (24h rang 112, 1h rang 235). Recherche 24h 63.95 (rang 2), 1h 32.30.
- 2026-12-09 : H-0018 (mélange 60 % H-0017 / 40 % champion public gemini-4-argon) : recherche 24h 58.81 (rang 1), 1h 31.94 (rang 124) ; dev 6.396 contre 6.14 (1h mieux, reward 24h moins bon). Holdout à faire (budget du jour épuisé).
- 2026-12-09 : H-0019 (autres idées argon : back_ev, sécante, fwd_pow, sig_step, GK) : aucun gain robuste. Abandonné.
- 2026-12-10 : H-0020 (autres champions autoquant en 3e composante) : aucun gain significatif. Trois champions non testés (artefacts pickle). Abandonné.

- 2026-12-10 : juge étendu à com-equ-24h + HYPE (accord humain, eval.lock 3c8fb036). Dev : H-0021 (modèle com-equ dédié) 5.126 vs H-0022 (=H-0018) 4.852. Rangs H-0021 : crypto-24h 60, crypto-1h 213, com-equ-24h 196. Meilleur candidat : H-0021.
- 2026-12-10 : calendrier + dates de résultats Nasdaq (accord humain, eval.lock ee2c4b49). H-0023 (saut de variance aux résultats) dev 5.19 vs 5.126 ; NVDAX 135 → 116. Bug du juge : cache keyé sur modeling.py seul (H-0023 avait d'abord reçu les prédictions de H-0021) ; contourné, correction proposée à l'humain. Meilleur candidat : H-0023.
- 2026-12-10 : veille amont. synth-lib : HEAD = 3efaeb06 = commit épinglé, rien de neuf. synth-subnet : installé 2cfb24b (2026-09-14), HEAD 769abfd (2026-11-24), 38 commits. Rien ne change le scoring de nos 3 compétitions (CRPS, fenêtres, beta identiques) : juge toujours fidèle. Changements notables : burn de 22 % de l'émission mineurs (2026-10-19) ; VHFT par actif (BTC/ETH/SOL/XRP), part par compétition 1/4 ; fréquences de prompts (v1.15.0, 2026-10-28) : crypto-1h chaque minute, crypto-24h toutes les 12 min, com-equ toutes les 144 min (le juge suit les prompts réels via l'API, rien à changer) ; skill officiel « synth-miner » qui déploie en un coup un champion autoquant (pick_champion.py) : une partie du terrain sert probablement les mêmes champions qu'argon ; rapport research/TimesFM3_report.pdf. Prochaine veille : comparer à 769abfd.
- 2026-12-10 : H-0025 (vendredi soir comme samedi, com-equ) : recherche 55.89 → 53.91 sur 8 actifs, mais dev 5.123 < 5.19 (H-0023) : rejeté. H-0024 : Chronos-2/3 zero-shot et hybride sans gain en recherche (voir notes). Part argon en 1h : 0.4 reste optimale. Meilleur candidat : H-0023.
- 2026-12-10 : dev allongé à 3 semaines (2026-11-03 → 11-24, accord humain, eval.lock b69d716d), crypto-1h toutes les 20 min, limite 180 min ; données dev préparées. Recherche arrêtée au 2026-11-03 ; nouveau mode quick_eval NOFIELD sur 2026-11-27 → 12-08 (prix seuls). H-0026 : 1h, dynamique dans les trajectoires sans gain ; la dégradation 1h vient de novembre (régime + terrain qui progresse) ; réglages 1h sur un plateau. À faire : évaluer H-0023 (et H-0018 en référence) sur le nouveau dev (budget du jour épuisé).
- 2026-12-10 : part argon en crypto-24h, fenêtre sans terrain 2026-11-27 → 12-08 (CRPS moyen géométrique, plus bas = mieux) : 0.0 → 7244.2, 0.2 → 7232.1, 0.4 → 7227.9, 0.6 → 7230.9. 0.4 (actuel) reste le meilleur, écarts < 0.3 %. DVOL Deribit : signal 1h faible (voir H-0026). Script de fine-tuning Chronos-2 prêt (research/finetune), à lancer par l'humain sur Kaggle (recommandé d'abord) ou Lium.
- 2026-12-11 : dev 3 semaines (lock b69d716d). H-0023 11.661, H-0022 (=H-0018) 11.128. crypto-24h rang final 1, rang moyen/round 32 (biais : 11-03→11-17 dans la fenêtre de recherche des réglages crypto) ; crypto-1h 213 / 206 ; com-equ 179 / 214 (H-0018 : 231 / 237). Fine-tune Kaggle Chronos-2 1h : −0,13 % net, abandonné (H-0024). Durée d'une éval 3 semaines : 169 min (plafond 180).
- 2026-12-11 : H-0027 (com-equ argon 0,7) rejeté sur dev 3 semaines : 11.111 vs 11.661 ; com-equ 237 de rang moyen/round (H-0023 : 214), pire sur les 8 actifs. Recherche et dev divergent en com-equ : outil de recherche à vérifier.
- 2026-12-11 : quick_eval affiche round_rank (rang moyen par prompt). En com-equ le rang de la moyenne oscille 2↔225 d'une semaine à l'autre, le rang par round reste 120–155 : réglages à faire désormais sur round_rank.
- 2026-12-11 : disque plein (cache de prédictions du juge data/work = 52 Go, ~8 Go par candidat évalué sur 3 semaines) : 1re éval H-0028 perdue (verdict error). Caches supprimés sauf H-0023. Nettoyer data/work/cand_* régulièrement.
- 2026-12-11: H-0028 (com-equ clip_q 0.999) dev 3w = 11.932 vs H-0023 11.661 (no_gain by threshold); com-equ final 125 (179), round 202.4 (213.7), 7/8 assets better. New best on dev, partly in-sample (11-03→10 used to choose it).
- 2026-12-12 : veille amont. synth-subnet : HEAD 769abfd, inchangé. synth-lib : nouveau HEAD a871252 (2026-12-11, « Event calendar: flag earnings dates the company has not confirmed », #100). Il ajoute une colonne `confirmed` au calendrier (faux pour une date de résultats projetée par Nasdaq tant que l'entreprise ne l'a pas annoncée) et `confirmed_at` au ledger. Aucun changement de scoring (CRPS, fenêtres, beta, verdict) : juge toujours fidèle, pas besoin de mise à jour. Impact possible : notre calendrier (synth-lib 3efaeb06) traite les dates de résultats projetées comme certaines ; à vérifier si une date projetée a été déplacée sur nos fenêtres. API scores BTC 86400 du 2026-12-11 : 503, pas de vérification possible aujourd'hui. Prochaine veille : comparer à synth-subnet 769abfd, synth-lib a871252.
