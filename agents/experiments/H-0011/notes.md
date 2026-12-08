# H-0011 : H-0010 + profil de volatilité séparé semaine / week-end (24h)

## Données de recherche élargies
- `research/fetch_history.py` récupère les prix minute depuis le 2026-09-01 et les scores du champ du 2026-10-04 au 11-03, dans `data/research_field`.
- La fenêtre de réglage passe de 13 à 43 jours (06/10→17/11), toujours avant dev.
- Hors échantillon (octobre), H-0010 obtient : 24h 89,4 (rang 246) et 1h 34,6 (rang 242). Cela confirme que son bon rang sur train venait des krachs.

## Diagnostic
- En 24h, nous perdons surtout les lendemains de choc. Le pire cas, ce sont les **samedis** (10/10, 31/10, 7/11) : nous y sommes environ 2× trop larges (rapport prévu/réalisé de 1,75 à 1,96).
- Le profil horaire unique mélangeait semaine et week-end.
- Une volatilité longue robuste (médiane des jours) ne change presque rien : 89,4 contre 90,8.

## Modèle
Le profil saisonnier est séparé semaine / week-end (wk=true, tranches de 2 h, shrink_fine=0.2).
- 24h : nu=0, eta=0.45, hl_short=120, scale=0.9, shrink=0.6, contexte 30 j.
- 1h : inchangé par rapport à H-0010. Le profil week-end n'y apporte rien (36,3 à 37,0 contre 36,0).

## Résultats
| | H-0010 | H-0011 |
|---|---|---|
| quick_eval 24h, 43 j (score / rang) | 90,8 / 241 | **72,9 / 125** (médiane du champ 73,4) |
| Score dev officiel | 1,151 | **1,431** |
| crypto-24h, rang dev | 234 | **202** |
| crypto-1h, rang dev | 242 | 242 |

Verdict `no_gain` : le gain (+0,28) est sous le seuil `min_improvement` de 1,0. Le score officiel (récompense relative au meilleur, après softmax) ne bouge vraiment qu'en approchant du haut du classement.

## Pistes testées ensuite, sans gain (24h, fenêtre de 43 j, score normalisé ; H-0011 = 72,9)
- **Échelle par actif :** 0,9 reste optimal pour BTC et ETH. Le rang y est très sensible : ±5 % d'échelle font passer BTC de la 52ᵉ à la 165ᵉ place.
- **HAR réestimé sur le contexte de chaque prompt** (`research/models/har_vol.py`) : 98,7, ou 81,6 en mélange 50/50. Les cibles 24h se chevauchent sur environ 22 jours : c'est trop bruité.

## Vol-of-vol adaptative en 24h (recherche, après H-0011, fenêtre 2026-10-06 → 11-17, every=3)

Base H-0011 : 72.93 (rang 125/257). Code : `research/models/param_vol.py` (`adapt`).

| Variante | Score |
|---|---|
| eta × (court/long)^0.25 (`ratio`, pow 0.5) | 74.05 |
| eta × (court/long)^0.5 (pow 1.0) | 77.58 |
| eta × (court/long)^-0.25 (pow -0.5) | 73.07 |
| eta × (court/long)^-0.5 (pow -1.0) | 74.5 |
| pow -0.5, eta 0.35 | 73.82 |
| eta = k × std(log var journalière, 14 j) (`vov`), k = 0.7 / 1.0 / 1.4 | 75.26 / 75.92 / 88.16 |
| multiplicateur tiré des erreurs de prévision empiriques du contexte (`emp`), échelle 1.0 / 0.7 / 0.5 | 76.97 / 79.09 / 80.57 |
| `emp`, scale 1.0 | 85.09 |

Conclusion : aucun gain. Un eta constant de 0.45 reste le meilleur ; l'adaptation ajoute surtout du bruit.
Les erreurs empiriques sont trop larges : 30 jours de contexte contiennent les krachs de novembre, ce qui élargit les jours calmes, là où on perd déjà.
