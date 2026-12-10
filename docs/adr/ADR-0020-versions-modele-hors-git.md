---
title: ADR-0020 — Versions du modèle hors du dépôt Git
date: 2026-12-10
tags: [adr, architecture, modele, git, artefacts, mlops, audit]
aliases: [ADR-0020, Modèles hors Git, artifacts/models]
status: Accepté
---

# ADR-0020 — Versions du modèle hors du dépôt Git

**Status :** Accepté
**Date :** 10/12/2026
**Origine :** audit de cohérence du 10/12/2026 (journal `2026-12-10-audit-coherence`)
**Remplace en partie :** [ADR-0002 — Stockage des artefacts du modèle](ADR-0002-stockage-artefacts-modele.md) : le format `artifacts/models/<X.Y.Z>/` (manifeste, empreinte SHA-256, versions immuables) reste valable ; seule la question « ces fichiers vont-ils dans Git ? » est tranchée ici.

## Contexte

- Les versions `1.0.0` et `1.1.0` (jeu synthétique) étaient commitées dans `artifacts/models/` ; la version `2.0.0` (commandes ERP, [ADR-0012](ADR-0012-cible-express-regle-metier-erp.md)) n'existait que sur le poste de développement, et `.gitignore` avait été modifié localement, sans commit, pour ignorer `artifacts/models/`.
- Le réentraînement planifié ([ADR-0013](ADR-0013-orchestration-reentrainement.md)) publie une version par jour (`erp-AAAAMMJJ`) : les commiter ferait grossir le dépôt de binaires `joblib` sans revue possible.
- Les versions ERP sont entraînées sur des commandes clients : même pseudonymisées ([ADR-0019](ADR-0019-donnees-personnelles-architecture.md)), elles n'ont pas à être publiées sur GitHub.
- L'image Docker n'embarque aucun modèle ([ADR-0009](ADR-0009-conteneurisation-image-docker.md)) : il est monté en lecture seule. Les tests entraînent leur propre modèle (`tests/conftest.py`). Ni la CI ni l'image n'ont besoin des fichiers commités.

## Options

| Option | Avantage | Inconvénient |
|---|---|---|
| A. Tout commiter | Un clone suffit pour lancer l'API | Binaires dans l'historique, versions ERP publiées, réentraînement quotidien impossible à suivre |
| B. Commiter seulement les versions synthétiques | Démo immédiate | Deux règles pour un même dossier ; la version servie (2.0.0) reste absente du dépôt |
| C. **Aucune version dans Git** : le modèle est un artefact produit par `scripts/train.py` | Une seule règle ; aucun binaire ni donnée client dans Git ; cohérent avec le réentraînement | Un nouveau clone doit entraîner avant de lancer l'API (une commande, quelques secondes en synthétique) |
| D. Git LFS ou MLflow Model Registry | Partage entre machines | Service ou quota supplémentaire ; prévu par l'ADR-0002 quand l'API tournera sur plusieurs machines |

## Décision

**Option C.** `artifacts/models/` est ignoré par Git (`.gitignore`) et les versions `1.0.0` et `1.1.0` sont retirées de l'index (`git rm --cached` : les fichiers restent sur les postes, et dans l'historique Git). La traçabilité d'une version passe par son manifeste et son run MLflow (`mlflow_run_id`, [ADR-0007](ADR-0007-suivi-experiences-mlflow.md)), pas par Git.

- `MODEL_VERSION=1.1.0` reste la valeur d'exemple (`.env.example`, `docker-compose.yml`) : c'est la version reproductible partout (`python scripts/train.py --version 1.1.0`).
- Le poste qui sert le modèle ERP règle `MODEL_VERSION=2.0.0` dans son `.env` (non versionné).

## Conséquences

- Démarrage d'un clone : `python scripts/train.py --version 1.1.0` avant `uvicorn` ou `docker compose up` (déjà indiqué dans le README et le guide Docker).
- En production (Azure, [ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md)), les versions vivront dans un stockage objet ou un registre (option D de l'ADR-0002) ; `FileModelRepository` reste l'implémentation locale du port `ModelRepository`.
- Les anciennes versions restent récupérables dans l'historique Git (`git show v1.1.0:artifacts/models/1.1.0/model.joblib`).

## Critères de réexamen

- L'API tourne sur plusieurs machines ou en Blue/Green réel : passer à l'option D.
- Un correcteur doit lancer l'API sans entraîner : publier une version synthétique comme pièce jointe d'une release GitHub plutôt que dans le dépôt.

Related: [ADR-0002](ADR-0002-stockage-artefacts-modele.md) · [ADR-0007](ADR-0007-suivi-experiences-mlflow.md) · [ADR-0009](ADR-0009-conteneurisation-image-docker.md) · [ADR-0012](ADR-0012-cible-express-regle-metier-erp.md) · [ADR-0013](ADR-0013-orchestration-reentrainement.md) · [ADR-0019](ADR-0019-donnees-personnelles-architecture.md) · [Architecture](../architecture.md)
