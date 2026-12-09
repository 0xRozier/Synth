# H-0019 : autres idées du rapport gemini-4-argon (recherche seule, base H-0017)

Fenêtre 2026-10-06 → 11-17. 24h à every=3, base 63.95 (sans la période du krach, → 11-09 : 56.41). 1h à every=12, base 32.93.

| Idée | 24h | 24h sans krach | 1h |
|---|---|---|---|
| Retrait des événements passés (calendrier + 9:30/10:00 ET) de l'historique de vol (`back_ev` 1.0) | 63.73 | – | 33.36 |
| Projection sécante `eta_tot` 1.05 / 0.95 | 64.13 / 63.94 | – | – / 32.89 |
| Profil saisonnier forward aplati `fwd_pow` 0.6 / 0.7 / 0.8 / 1.2 | 63.27 / 62.01 / 61.68 / 70.07 | 0.8 : 56.68 | 0.8 : 33.03 |
| `fwd_pow` 0.7 + `back_ev` 1.0 | 62.11 | – | – |
| Multiplicateur log-normal par pas `sig_step` 0.2 (24h) / 0.15 (1h) | 64.61 | – | 33.00 |
| Estimateur par range (Garman-Klass) `gk_w` 0.5 / 1.0 | 65.05 / 68.73 | 0.5 : 56.70 | – |

Conclusion : aucun gain robuste.
- Le gain de `fwd_pow` 0.8 en 24h vient entièrement de la période du krach : sans elle, c'est légèrement pire.
- Bug corrigé dans `past_event_factor` : les minuits de New York se construisent date par date pour passer le changement d'heure du 11-01.
- Le gros levier tiré d'argon reste le mélange de trajectoires avec son champion (H-0018) et les trois mécanismes de H-0017.
