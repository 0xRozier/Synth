# H-0023 — H-0021 + saut de variance aux publications de résultats

Le calendrier du juge contient depuis le 2026-12-10 les dates de résultats Nasdaq (NVDA, TSLA, AAPL,
GOOGL, SPCX ; événement EARNINGS, connu 7 jours avant, ancré à 16:00 NY quand la séance n'est pas donnée).

Changement : seul le modèle com-equ (equ_model.py) change. Après une publication concernant l'actif,
la variance par pas reçoit un ajout `ern_k * exp(-(minutes depuis la publication) / ern_decay)`, en
unités du profil saisonnier (moyenne 1). Retenu : ern_k = 400, ern_decay = 60 min, soit environ 17 jours
de variance moyenne concentrés dans l'heure qui suit (≈ 4 écarts-types journaliers, l'ordre de grandeur
d'un mouvement de résultats).

## Recherche (quick_eval, com-equ, plus bas = mieux, rang /257)

AAPLX + GOOGLX, 2026-10-10 → 11-17, 1 prompt sur 4 (2 publications : GOOGL 10-28, AAPL 11-02) :

| ern_k | 0 | 20 | 60 | 150 | 400 | 800 | 1600 |
|---|---|---|---|---|---|---|---|
| score | 66.73 (r196) | 62.0 | 58.49 | 54.97 | **51.61 (r100)** | 50.6 (r95) | 51.98 |

Variantes avec ern_k 150 : decay 20 → 60.36, decay 180 → 55.08, saut supplémentaire à l'ouverture
suivante (ern_open 30) → 54.45, part argon 0.2 → 55.79. Exclure de l'estimation les 24 h après une
publication passée (ern_excl 24, avec ern_k 20) → 63.74 contre 62.0 : rejeté.

Contrôle hors réglage, TSLAX + SPCX, 2026-10-18 → 10-24, tous les prompts (publications SPCX 10-20, TSLA 10-21) :
ern_k 0 → 149.0, 150 → **83.8 (rang 1)**, 400 → 104.5 (rang 2), 800 → 149.0.
Par jour de publication (score moyen, médiane du terrain) : SPCX 10-20 583 → 149 (k=400), médiane 691 ;
TSLAX 10-21 315 → 229, médiane 380. À k=800, TSLAX se dégrade (473) : trop large.

Le meilleur k varie selon la publication (150 à 800) ; 400 est le compromis. Seulement 4 publications
vues : le dev (NVDA 11-17, jamais utilisé pour régler) est le vrai test.

## Première évaluation dev invalide (bug du cache du juge)

La première évaluation (5.126) a réutilisé les prédictions de H-0021 : le juge nomme son cache
`cand_<sha256(modeling.py)>_<split>` et H-0023 ne modifiait que equ_model.py, avec un modeling.py
identique à celui de H-0021. Les prédictions n'ont pas été régénérées. Contournement sans toucher au
juge : une ligne de commentaire en tête de modeling.py, puis nouvelle évaluation (ci-dessous).
Correction proposée à l'humain : clé de cache = hash de tout le dossier candidat + du ledger du calendrier.

## Évaluation dev valide (2e passage)

Score 5.19 (H-0021 : 5.126), verdict no_gain (gain < seuil +1.0).
Seul NVDAX change (publication NVDA le 11-17, jamais utilisée pour régler) : rang moyen 135 → **116**.
com-equ-24h : rang moyen par round 176.0 → 167.3, récompense vs top 0.0087 → 0.0106, rang final 196 → 195.
Crypto inchangé. Gain réel mais petit sur dev, car une seule publication tombe dans la fenêtre.

## Évaluation dev valide (2e passage)

Score 5.19 (H-0021 : 5.126), verdict no_gain (gain < seuil +1.0).
Seul NVDAX change (publication NVDA le 11-17, jamais utilisée pour régler) : rang moyen 135 → **116**.
com-equ-24h : rang moyen par round 176.0 → 167.3, récompense vs top 0.0087 → 0.0106, rang final 196 → 195.
Crypto inchangé. Gain réel mais petit sur dev, car une seule publication tombe dans la fenêtre.

## 2026-12-11 — 3-week dev (2026-11-03 → 11-24, judge lock b69d716d)

| | H-0022 (= H-0018) | H-0023 |
|---|---|---|
| score | 11.128 | **11.661** |
| crypto-24h final rank / mean rank per round / reward vs top | 1 / 32.1 / 0.183 | 1 / 32.1 / 0.183 |
| crypto-1h | 213 / 206.0 / 0.148 | 213 / 206.0 / 0.148 |
| com-equ-24h | 231 / 237.0 / 0.0022 | **179 / 213.7 / 0.0181** |

com-equ per asset (mean rank per round), H-0018 → H-0023: XAU 104→108, SP500 220→196, WTIOIL 222→190,
NVDAX 232→211, GOOGLX 238→182, TSLAX 241→235, AAPLX 238→193, SPCX 234→229.

Caveat on crypto-24h: H-0011…H-0018 were tuned in research on 2026-10-06 → 11-17, so 11-03 → 11-17 (2 of the
3 dev weeks) is in-sample for the crypto settings. The clean week (11-17 → 11-24) gave mean rank 139 per round.
Run time 10 143 s, close to the 180-min cap.

Per week, crypto-24h, research tool (rank of the mean CRPS, every 3, 5 assets):
11-03→11-10 rank 156 (ours 73.8, median 68.x) ; 11-10→11-17 rank 2 (113.1, median 159) ; 11-17→11-24 rank 48
(129.0). The 3-week rank 1 comes from the mid-November crash week, where we are much wider than the field's median.
