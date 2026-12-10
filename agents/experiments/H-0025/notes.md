# H-0025 — H-0023 + vendredi soir (après 17 h NY) traité comme le samedi (com-equ)

Diagnostic (recherche, AAPLX+GOOGLX) : les prompts partant le vendredi perdaient le plus face à la médiane (+14).
Option fri_h : à partir de cette heure NY le vendredi, le profil saisonnier du samedi est utilisé (estimation et prévision).

Recherche (2026-10-10 → 11-17, 1 prompt sur 4, plus bas = mieux) :
- AAPLX+GOOGLX : 51.61 → fri_h 16 : 50.52, 17 : 50.23, 18 : 50.23, 20 : 50.5. wk_scale 0.8 : 51.71, 1.25 : 51.88 (rejeté).
- 8 actifs : 55.89 → 53.91 (7/8 mieux, WTIOIL stable). Le candidat reproduit 50.23.

Dev (juge officiel) : **5.123** contre 5.19 pour H-0023. com-equ-24h rang moyen par round 167.3 → 185.3,
rang final 195 → 207. Moins bon sur 7/8 actifs (XAU 70 → 63 mieux ; NVDAX 116 → 134, GOOGLX 227 → 232, SP500 189 → 199, TSLAX 187 → 203).

Verdict : rejeté. Le gain de recherche ne se retrouve pas sur la semaine de dev ; probablement propre aux
vendredis d'octobre-novembre de la fenêtre de recherche (5 à 6 vendredis seulement). H-0023 reste le meilleur.
