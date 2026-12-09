# H-0018 : mélange de trajectoires H-0017 (60 %) et champion gemini-4-argon (40 %)

Le champion public de gemini-4-argon (synthdataco/autoquant, campagne 6, licence MIT) est copié sans modification dans `candidate/argon_model.py`, avec la mention de licence. Il reçoit les 7 derniers jours de contexte.
Ses tables ont été calibrées sur des données jusqu'au 2026-09-07 : pas de lookahead sur nos fenêtres.
Chaque modèle tire son propre plan complet de trajectoires pour sa part (paires antithétiques, multiplicateurs stratifiés). Prendre les k premières trajectoires d'argon biaisait le sous-ensemble : 0.6 → 62.8 et 0.7 → 65.44 avec ce bug.

## Recherche (2026-10-06 → 11-17)
- Argon seul : 24h 70.15 (rang 53), 1h 33.45 (rang 225). Moins bon que H-0017 seul (24h 63.95, 1h 32.30 à every=6).
- **24h** (every=3), selon la part argon :
  - 0 → 63.95 ; 0.3 → 59.11 ; **0.4 → 58.81 (rang 1/257)** ; 0.5 → 59.23 ; 0.7 → 61.71.
  - Sans la période du krach (→ 11-09) : 56.41 (rang 117) → **49.23 (rang 1)**.
- **1h** (every=12), selon la part argon : 0 → 32.94 (rang 181) ; 0.2 → 32.16 ; **0.4 → 31.94 (rang 124)**, au niveau de la médiane du field (~31.6).

Les deux modèles se trompent de façon assez indépendante : le mélange bat largement chacun des deux.

## Dev officiel
**6.396** (verdict no_gain), contre 6.14 pour H-0017.
- 1h : rang 217 (contre 235), reward_vs_top 0.1157 (contre 0.0947).
- 24h : rang lissé 57 (contre 112), mais reward_vs_top 0.0122 (contre 0.0281) et reward_rank 196 (contre 122). Le rang moyen par round est identique (146.3).
- Par actif en 24h, le mélange est plus régulier mais n'a plus les pics au rang 1 de H-0017 (BTC, XRP).

Le dev (1 semaine) ne confirme pas l'ampleur du gain de recherche. À valider sur le holdout (budget du jour épuisé).
