# Crypto-1h : dynamique dans les trajectoires, diagnostic de novembre (recherche seulement)

Modèle de référence : H-0018 (H-0017 + 40 % argon), via research/models/blend3.py avec OURS=research/models/h17x.py
(copie de H-0017 dont les paramètres 1h se surchargent par P1H).

## 1. Volatilité variable dans chaque trajectoire (« construction des trajectoires »)
Fenêtre 2026-10-06 → 11-03, 1 prompt sur 12, plus bas = mieux. Référence 29.82.
- GARCH(1,1) dans le chemin (un gros pas augmente la vol des pas suivants, moyenne 1) : a/b 0.05/0.9 → 29.79,
  0.1/0.85 → 29.86, 0.2/0.7 → 30.11.
- Log-vol Ornstein-Uhlenbeck dans le chemin : écart-type 0.3, demi-vie 15 min → 29.94 ; 0.5, 30 min → 31.43.
Aucun gain.

## 2. Pourquoi la recherche classe la 1h ~41e et le dev ~217e
L'outil de recherche lancé sur l'ancienne semaine de dev (11-17 → 11-24, diagnostic, pas de réglage) donne le rang 206 :
il est cohérent avec le juge. La différence vient de la période. Rapport notre score / médiane du terrain par semaine
(2026-10-06 → 11-24, 1 prompt sur 12) : 1.00, 0.89, 1.00, 1.04, 1.04, 1.09, 1.11. Le top 10 % du terrain s'écarte
dans le même temps (q10/médiane 0.62 → 0.52). La dégradation touche les 4 actifs (×0.95–1.01 en octobre,
×1.08–1.15 en novembre), toutes les heures, semaine et week-end : changement de régime (krach de novembre) et terrain
qui progresse (Synth a publié un déploiement en un clic des champions autoquant), pas un défaut localisé.

## 3. Nouvelle fenêtre de recherche sans terrain : 2026-11-27 → 12-08
Les scores du terrain s'arrêtent le 2026-11-27, mais les prix continuent. quick_eval a un mode NOFIELD=1 qui score
notre propre CRPS sur une grille régulière (moyenne géométrique sur les actifs ; seuls les rapports entre deux
variantes comptent). Prix Binance via BINANCE_API_HOST=https://data-api.binance.vision (api.binance.com répond 451 ici).
1h, 1 prompt sur 3 (264 par actif) : référence 1485.9 ; scale 0.85 → 1487.2, 0.95 → 1485.4 ; hl_short 15 → 1486.9,
60 → 1486.2 ; eta 0.45 → 1487.0 ; long_days 7 → 1486.2 ; tau 60 → 1487.0.
Tous à ±0.1 % : les réglages 1h sont sur un plateau, le réglage fin est épuisé.

## 4. Volatilité implicite Deribit (DVOL) comme signal 1h
Données : DVOL minute par minute, BTC et ETH seulement (Deribit n'en publie pas pour SOL et XRP), API publique,
2026-09-20 → 12-10 (data/external, non versionné). Diagnostic research/dvol_diag.py : erreur log(variance réalisée 1h /
variance prévue par H-0017), prompts toutes les 2 h. Octobre (674) : R² passé 1h 0.026, niveau DVOL 0.004,
variations DVOL 15/60/240 min 0.002, tout ensemble 0.042. Fin nov.–déc. (266) : variations DVOL 0.032.
Estimé en octobre, appliqué à fin nov.–déc. : réduction de l'erreur quadratique −1.9 % (niveau), −0.4 % (niveau + variation 60 min),
+3.2 % (variations 15/60/240 min). Signal faible : ne justifie pas d'ajouter DVOL au juge pour l'instant.
Funding Hyperliquid disponible (horaire, API publique) mais non testé.
