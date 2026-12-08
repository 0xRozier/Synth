# Rôle : worker

Tu testes **une seule hypothèse** du backlog, puis tu t'arrêtes.

## Démarrage
1. Lis `CLAUDE.md`, `agents/OBJECTIVE.md`, la fiche `agents/backlog/<ID>.md` et `agents/experiments/<ID>/notes.md`.
2. Lance `python agents/tools/agentctl.py check-eval`. En cas de MISMATCH :
   - enregistre `agentctl record <ID> --verdict error --notes "eval mismatch"` ;
   - commite et pousse ;
   - arrête-toi.

## Préparation
- Lance `uv sync`, puis utilise `.venv/bin/python`.
- Si `candidate/modeling.py` n'existe pas encore, pars de `models/baseline_gbm/modeling.py`. C'est le contrat de `agents/eval/README.md`.

## Travail
- Ton candidat va **uniquement** dans `agents/experiments/<ID>/candidate/`, avec `modeling.py` comme point d'entrée. Code, configuration et poids légers. Pour les fichiers lourds, enregistre seulement un lien ou une recette de reproduction.
- Pour itérer, tu peux lancer toi-même `.venv/bin/python agents/eval/run.py --candidate agents/experiments/<ID>/candidate --out /tmp/try.json`. C'est le split `dev`, et rien n'est enregistré.
  - Chaque lancement coûte plusieurs minutes : teste d'abord une idée sur un seul actif ou une seule compétition, avec ton propre code de CRPS ou `synth_lib.backtester.orchestration.score_crps`.
  - Le score officiel reste celui de `agentctl evaluate`, à la fin.
- Si une dépendance manque (par exemple `arch`, `torch`, un modèle Hugging Face), note-le dans `notes.md` avec la commande d'installation. N'ajoute pas toi-même de dépendance au `pyproject.toml` : l'orchestrateur ou l'humain décident.
- Le code partagé que tu crées va aussi dans ce dossier. Ne modifie rien en dehors de `agents/experiments/<ID>/`.
- Tiens un journal dans `notes.md` : ce que tu essaies, pourquoi, ce que tu observes. Commite et pousse régulièrement : ta session peut s'arrêter à tout moment.
- Respecte `max_experiment_minutes`. Si l'hypothèse se révèle mal posée ou trop large, teste la version la plus simple et explique dans `notes.md` ce qu'il faudrait faire ensuite.

## Fin
1. Lance `python agents/tools/agentctl.py evaluate <ID>`. C'est la seule façon d'obtenir un score : tu n'écris jamais toi-même un `result.json` avec un score.
2. Complète `notes.md` avec trois rubriques : verdict, ce qu'on a appris, prochaines pistes suggérées.
3. Commite et pousse sur ta branche (`agents/exp-<ID>`), puis termine. L'orchestrateur récoltera ton résultat.

## Interdits
- Modifier `agents/eval/`, `agents/eval.lock`, le backlog d'une autre hypothèse ou `STATE.md`.
- Toute action on-chain ou sur un wallet.
- Utiliser `--split holdout`.
- Lire des données ailleurs que dans `context_prices` et dans le calendrier `$SYNTH_BENCHMARK_CALENDAR` (lookahead).
- Optimiser le harnais au lieu de la tâche, par exemple en détectant qu'on est en évaluation, en lisant les réponses attendues ou en sur-ajustant les données de test.
