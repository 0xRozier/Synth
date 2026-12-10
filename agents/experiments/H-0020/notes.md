# H-0020 : autres champions publics d'autoquant en 3e composante (recherche seule)

Base H-0018 (60 % H-0017 + 40 % argon) : 24h 58.81. Fenêtre 2026-10-06 → 11-17, every=3.

## Seuls, en 24h (H-0017 seul : 63.95, argon seul : 70.15)
| Champion | Date limite des données | 24h |
|---|---|---|
| opus-5-5, campagne 6 | 10-11 | 78.95 |
| fable-5-1, campagne 3 | 08-29 | 86.55 |
| gpt-6-astra, campagne 4 | 09-14 | 86.66 |
| gpt-6-astra, campagne 6 | 10-11 | 107.36 |

Non testés, parce qu'ils chargent des artefacts **pickle** et que désérialiser un pickle tiers peut exécuter du code arbitraire :
- claude-opus-5, campagne 2 (score live 33.5) ;
- opus-5-5, campagne 4 (29) ;
- gpt-6-astra, campagne 3.

## En 3e composante (au-dessus de H-0018)
| Champion | Part | 24h |
|---|---|---|
| opus-5-5 c6 | 0.15 | 58.52 |
| opus-5-5 c6 | 0.30 | 58.79 |
| fable-5-1 c3 | 0.15 | 59.49 |
| gpt-6-astra c4 | 0.15 | 59.83 |

Conclusion : aucun gain significatif. Le −0.29 d'opus-5-5 c6 est dans le bruit, et ses données vont jusqu'au 10-11, ce qui recouvre le début de la fenêtre. On garde H-0018.
