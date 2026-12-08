# Système d'agents autonomes de R&D pour Synth (Bittensor SN50)

Les agents améliorent `modeling.py`, le générateur de trajectoires de prix d'un mineur Synth.
- Le juge local `eval/` rejoue l'historique avec le backtester officiel `synth-lib`, sans lookahead.
- Il compare le candidat aux vrais mineurs du subnet, à partir de leurs scores CRPS publiés.
- Point de départ : `models/baseline_gbm/` (mouvement brownien géométrique).

## Principe
```
            ┌───────────── tâche planifiée (toutes les 4–6 h) ─────────────┐
            │  ORCHESTRATEUR (session neuve à chaque cycle)                 │
            │  récolte → met à jour STATE → entretient backlog → lance       │
            └──────┬──────────────────────┬──────────────────────┬──────────┘
                   │ create_session       │                      │
             WORKER H-0007          WORKER H-0008          (budget)
           branche agents/exp-…    branche agents/exp-…
           candidat + evaluate     candidat + evaluate
                   │                      │
                   └────── résultats ─────┴──→ récoltés au cycle suivant

   VEILLE (tâche planifiée 1×/jour) : on-chain + règles du subnet → OBJECTIVE/STATE/backlog
   HUMAIN : écrit et verrouille eval/, publie les candidats « CANDIDAT À PUBLIER »
```

**Git est la seule mémoire.** Chaque agent démarre dans une session cloud neuve, lit l'état, fait sa tâche, commite, pousse et s'arrête. Rien ne repose sur un conteneur qui resterait allumé.

## Contenu
| Chemin | Rôle | Qui écrit |
|---|---|---|
| `../CLAUDE.md` | règles absolues pour tout agent | humain |
| `config.json` | subnet cible, budget, seuil de publication, branches | humain |
| `OBJECTIVE.md` | but et règles connues du subnet | humain + veille |
| `STATE.md` | meilleurs résultats, leader on-chain, journal | orchestrateur + veille |
| `backlog/H-XXXX.md` | une hypothèse par fichier | orchestrateur + veille |
| `experiments/H-XXXX/` | `candidate/`, `notes.md`, `result.json` | worker |
| `eval/` + `eval.lock` | juge unique (split `dev` pour les workers, `holdout` pour l'orchestrateur), verrouillé par empreinte | **humain uniquement** |
| `../models/baseline_gbm/` | modèle de référence | humain |
| `prompts/` | prompts des trois rôles | humain |
| `tools/agentctl.py` | gestion du backlog, budget, évaluation, verrou | – |
| `tools/onchain_snapshot.py` | relevé on-chain d'un subnet (burn, top, émissions, multi-mécanismes) | – |

## Les garde-fous
1. **Le juge est verrouillé.**
   - `agentctl evaluate` refuse de tourner si `eval/` ne correspond pas à `eval.lock`.
   - Les scores ne sont comparés qu'à verrou identique.
   - La CI (`.github/workflows/guard-eval.yml`) fait échouer toute branche `agents/exp-*` qui touche `eval/`.
2. **Aucun score écrit à la main.** Seul `agentctl evaluate` écrit un score.
3. **Un budget fixé dans `config.json`.** `agentctl budget` donne le nombre de workers autorisés maintenant, et l'orchestrateur n'en lance pas davantage.
4. **Aucun wallet dans le système.** La publication on-chain reste chez toi : l'orchestrateur écrit « CANDIDAT À PUBLIER » dans le journal, et c'est toi qui publies.

## Mise en route
1. **Installer l'environnement.** Dans chaque session :
   ```bash
   uv sync
   ```
   La première évaluation télécharge les prix (Binance via `data-api.binance.vision`) et les scores des mineurs (`api.synthdata.co`) dans `data/`, ce qui prend 15 à 30 minutes. Les suivantes réutilisent ce cache tant que le conteneur vit.
2. **Fusionner cette architecture**, puis créer la branche d'état :
   ```bash
   git push origin claude/happy-hopper-ruyl8t:agents/state
   ```
3. **Activer la veille.** Crée une tâche planifiée quotidienne avec le prompt « Lis et exécute `agents/prompts/watcher.md` », dans une nouvelle session à chaque déclenchement.
4. **Activer l'orchestrateur.** Crée une tâche planifiée toutes les 4 à 6 h avec le prompt « Lis et exécute `agents/prompts/orchestrator.md` », dans une nouvelle session à chaque déclenchement.
5. **Régler la cadence** sur ton abonnement. Chaque cycle et chaque worker consomment de l'usage :
   - commence avec `max_workers_per_cycle: 2` et un cycle toutes les 6 h ;
   - observe ta consommation pendant quelques jours ;
   - puis ajuste.
6. **Mettre à jour les fenêtres du juge.** Si l'API Synth recommence à publier des scores, l'humain avance les fenêtres de `eval/config.json`, relance `agentctl lock-eval`, puis réévalue les meilleurs candidats. Les scores ne sont comparables qu'à verrou identique.

## Commandes utiles
```bash
python agents/tools/agentctl.py status          # état du backlog, meilleurs scores, verrou
python agents/tools/agentctl.py list --status open
python agents/tools/agentctl.py new "Titre" --priority 2 --body "Description"
python agents/tools/agentctl.py budget
python agents/tools/onchain_snapshot.py 107 --days 7   # nécessite tools/requirements.txt
```

## Limites connues
- **Pas de GPU dans les sessions cloud.** Les modèles de fondation (TiRex, TimesFM, Chronos) tournent sur CPU, mais lentement. Pour un mineur en production, il faudra sans doute un GPU chez toi.
- **Le juge est un proxy.** Il ne note ni HYPE ni `com-equ-24h`, ne rejoue pas Synth Ultra, et s'arrête au 2026-11-27. Voir `eval/README.md`.
- **Accès réseau.** Les sessions cloud ont une liste d'hôtes autorisés. Le nœud archive Bittensor (`archive.chain.opentensor.ai`) et GitHub fonctionnent. D'autres hôtes, comme les stockages de données d'un subnet, peuvent devoir être ajoutés à l'environnement.
- **Branches.** Pousser vers `agents/state` et `agents/exp-*` depuis les sessions cloud doit être autorisé pour ce dépôt. À vérifier lors du premier cycle.
