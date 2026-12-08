# Objectif

> Fichier maintenu par l'humain. L'agent de veille complète la section « Règles connues du subnet ».

## Cible
**Synth, Bittensor SN50.** Les mineurs envoient 1 000 trajectoires de prix simulées par question (« prompt »). Le validateur les note par CRPS face aux prix réalisés. Il classe ensuite les mineurs à partir d'une moyenne glissante passée dans un softmax. Les émissions vont surtout aux premiers.

## But
Produire un `modeling.py` qui bat le meilleur candidat connu sur le **score dev** (`agents/eval/`, de 0 à 100), avec un **score holdout** cohérent. Viser 100, c'est-à-dire égaler le meilleur mineur du subnet.

## Ce qui compte comme progrès
- Un score dev strictement supérieur au meilleur de `STATE.md`, avec le même `eval.lock`.
- Tant que le score reste à 0 : un meilleur **rang moyen** et un meilleur **CRPS par actif** (voir `metrics`). C'est la marche à franchir avant de gagner quoi que ce soit.
- Un enseignement négatif bien documenté : une piste fermée ne sera pas retestée.

## Hors périmètre
- Toute action on-chain : inscription, poids, stake, mise en service d'un mineur.
- Lire des données hors de `context_prices` (lookahead).
- Copier les prédictions d'autres mineurs.
- Exploiter des failles du juge.

## Règles connues du subnet
_(La veille complète cette section, avec la date et la source.)_
- 2026-12-08, `synth-lib@3efaeb0`, `competition_config` :
  - `crypto-24h` : actifs BTC, ETH, SOL, XRP, HYPE. Pas de 5 min, lissage sur 10 jours, softmax β = −0,15.
  - `crypto-1h` : mêmes actifs. Pas de 1 min, lissage sur 5 jours, β = −0,3. Intervalles « gaps » inclus.
  - `com-equ-24h` : XAU, NVDAX, GOOGLX, TSLAX, AAPLX, WTIOIL, SPCX, SP500.
  - Synth Ultra (VHFT) est noté à part.
  - Les compétitions se partagent `reward_weight` à parts égales.
- 2026-12-08 : l'API `api.synthdata.co/validation/scores/historical` ne renvoie plus rien après le 2026-11-27 à 01:00 UTC. Les incentives on-chain continuent pourtant d'évoluer. C'est pourquoi les fenêtres d'évaluation sont figées avant cette date.
- On-chain, d'après l'analyse du dépôt `subnets` (2026-12-08) :
  - pas de burn ;
  - le premier mineur reçoit environ 15–20 % de l'incentive ;
  - ce premier mineur change presque chaque jour ;
  - environ 13 τ/j d'émission TAO pour le subnet.
