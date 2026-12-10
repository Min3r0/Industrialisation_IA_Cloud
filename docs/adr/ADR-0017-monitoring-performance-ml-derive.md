---
title: ADR-0017 — Solution de monitoring : performance du machine learning (dérive PSI/KS)
date: 2026-12-08
tags: [adr, architecture, monitoring, ml, mlops, derive, psi, ks, mlflow, seance-7]
aliases: [ADR-0017, Monitoring ML, Dérive de modèle, Data drift, PSI, Performance du modèle]
status: Accepté
---

# ADR-0017 — Solution de monitoring : performance du machine learning (dérive PSI/KS)

**Status :** Accepté et implémenté (voir « État de la mise en œuvre »)
**Date :** 08/12/2026
**Séance :** 7. Dans le tableau du cours #7 cet ADR porte le n° 0011.
Ensemble : [ADR-0014 — métriques](ADR-0014-monitoring-metriques-prometheus-grafana.md) · [ADR-0015 — traces](ADR-0015-monitoring-traces-opentelemetry-tempo.md) · [ADR-0016 — logs](ADR-0016-monitoring-logs-json-loki.md)

## Contexte

Le cours #7 range sous « Apprentissage » deux éléments à observer dans un système d'information : la **dérive de modèle** et l'*over-engineering*. Un modèle peut répondre 200 en 12 ms et rendre de mauvaises décisions : ni les métriques de service ([ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md)), ni les traces, ni les logs ne le voient.

Ce que l'on sait du modèle du projet :

- il prédit l'éligibilité d'une commande à la livraison express à partir de **12 variables** : 9 numériques (`hour`, `day_of_week`, `weekend`, `distance_km`, `order_value_eur`, `weight_kg`, `stock_available`, `preparation_time_min`, `carrier_capacity`) et 3 catégorielles (`weather`, `delivery_zone`, `customer_type`) (`domain/features.py`) ;
- depuis l'[ADR-0012](ADR-0012-cible-express-regle-metier-erp.md), l'étiquette d'entraînement est une **règle métier** et non une livraison réalisée. Ses métriques (ROC AUC 0,95…) mesurent la fidélité à la règle, **pas** la performance réelle. **La vérité terrain n'existe pas** : on ne peut calculer ni rappel ni précision en production ;
- les commandes de l'ERP arrivent en continu dans MongoDB, déjà lues par le port `OrderRepository` ([ADR-0011](ADR-0011-source-donnees-postgresql-mongodb.md)) et traduites par `ErpOrderTranslator` ;
- le réentraînement est déclenché par la fraîcheur des données, avec un minimum de 500 commandes ([ADR-0013](ADR-0013-orchestration-reentrainement.md)) ; il ne promeut **jamais** un modèle automatiquement ;
- chaque version publiée est **immuable** et protégée par une empreinte SHA-256 ([ADR-0002](ADR-0002-stockage-artefacts-modele.md)) ; chaque entraînement est tracé dans MLflow ([ADR-0007](ADR-0007-suivi-experiences-mlflow.md)) ;
- l'API ne conserve pas les entrées des prédictions, et ne doit pas le faire sans réflexion : ce sont des données de clients (RGPD, séance 8).

Conséquence : sans étiquette réelle, « performance du ML » ne peut signifier aujourd'hui que **détecter que les données ou les décisions ne ressemblent plus à celles de l'entraînement**. C'est un signal d'alerte, pas une mesure de qualité.

## Options considérées

| Option | Avantage | Inconvénient |
|---|---|---|
| A. Ne rien surveiller côté ML | Rien à faire | Un changement de population (météo, zone, saison, ERP) passe inaperçu jusqu'à l'incident |
| B. **Dérive des données et des prédictions calculée par un job Python maison (PSI + KS), exposée à Prometheus et tracée dans MLflow** | Aucune nouvelle dépendance (numpy et pandas sont déjà là) ; s'appuie sur ce qui existe (`OrderRepository`, orchestrateur, MLflow, Grafana) ; code testable (ports, injection) ; seuils explicites et discutables | Code à écrire et à maintenir ; seuils à calibrer |
| C. **Evidently AI** (rapports de dérive prêts à l'emploi) | Rapports riches, nombreux tests statistiques | Nouvelle dépendance volumineuse à verrouiller avec empreintes (ADR-0010) ; rapports HTML plus que métriques d'alerte ; moins de maîtrise sur ce qui est calculé |
| D. MLflow seul (journaliser des évaluations ponctuelles) | Déjà en place | Pas de surveillance continue, pas d'alerte |
| E. Service managé de surveillance de modèles du fournisseur | Peu de code | Dépendance au fournisseur ; suppose un modèle déployé par ses outils (ce n'est pas le cas) |

## Décision

**Option B.** Deux familles de signaux, sans toucher au contrat de l'API.

### 1. Dérive des données d'entrée (job planifié)

- **Profil de référence** : à l'entraînement, `ModelTrainer` écrit `reference_profile.json` à côté du modèle, dans `artifacts/models/<version>/`. Il contient, pour chaque variable, la distribution **du jeu d'entraînement** :
  - variables numériques à plus de 24 valeurs distinctes : bornes des déciles et proportion par tranche ;
  - variables catégorielles et numériques discrètes (`weekend`, `stock_available`, `day_of_week`, `hour`…) : fréquence de chaque valeur ;
  - nombre de lignes, taux de « oui » de l'étiquette.
  Le fichier est couvert par l'empreinte du `manifest.json` ([ADR-0002](ADR-0002-stockage-artefacts-modele.md)) : la référence ne peut pas être modifiée sans être détectée. Une version existante est immuable : **les modèles 1.0.0, 1.1.0 et 2.0.0 n'ont pas de profil** ; il faut publier une nouvelle version pour en avoir un.
- **Fenêtre de production** : les commandes des 7 derniers jours lues par `OrderRepository` ([ADR-0011](ADR-0011-source-donnees-postgresql-mongodb.md)), traduites comme à l'entraînement ([ADR-0012](ADR-0012-cible-express-regle-metier-erp.md)). Aucune donnée nouvelle n'est collectée ni stockée.
- **Indicateurs** pour chaque variable :
  - **PSI** (*Population Stability Index*) : somme sur les tranches de (part observée − part de référence) × ln(part observée / part de référence), avec un plancher de 0,0001 pour les tranches vides ;
  - **statistique de Kolmogorov-Smirnov** (écart maximal entre les deux distributions cumulées) pour les variables numériques continues, en complément.
- **Seuils (conventions usuelles, hypothèses à calibrer sur les premières mesures)** :

  | PSI | Lecture | Action |
  |---|---|---|
  | < 0,10 | stable | aucune |
  | 0,10 à 0,25 | à surveiller | avertissement (WARNING dans le journal, panneau orange dans Grafana) |
  | > 0,25 | dérive significative | alerte, **décision humaine** |

  Une alerte n'est émise que si la fenêtre compte **au moins 500 commandes** (même minimum que l'[ADR-0013](ADR-0013-orchestration-reentrainement.md)) : en dessous, l'indicateur est trop instable et l'exécution est journalisée comme *sautée*, avec son motif.
- **Exécution** : `scripts/monitor_model.py`, une fois ou en boucle (`--every-hours N`, comme `scripts/retrain.py`). La classe `DriftMonitor` reçoit par injection la source de commandes, le chargeur de profil, le traducteur et les *reporters* ; elle ne connaît ni Prometheus ni MLflow.
- **Restitution** (un port `DriftReporter`, trois adaptateurs) :
  - `PrometheusDriftReporter` : jauges `model_drift_psi{feature, model_version}`, `model_drift_ks{feature, model_version}`, `model_drift_sample_size`, `model_drift_last_run_timestamp_seconds`, exposées sur un port interne (9101) collecté par Prometheus ([ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md)) ;
  - `MlflowDriftReporter` : un run par exécution dans l'expérience `livraison-express-monitoring`, avec la `model_version` et le pire niveau comme étiquettes ([ADR-0007](ADR-0007-suivi-experiences-mlflow.md)) : on retrouve l'entraînement du modèle servi par sa version ;
  - `LogDriftReporter` : une ligne JSON par exécution ([ADR-0016](ADR-0016-monitoring-logs-json-loki.md)).

### 2. Dérive des prédictions (temps réel, sans stocker d'entrée)

L'API compte déjà les décisions et enregistre la probabilité de chaque prédiction ([ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) : `predictions_total{decision}`, `prediction_probability`). On expose en plus le **taux de « oui » de référence** du modèle servi (jauge `model_reference_positive_rate`, lue dans le profil). Grafana superpose les deux ; alerte si l'écart dépasse **10 points** pendant 24 h avec au moins 500 prédictions (hypothèse). C'est le seul signal calculé sur ce que l'API reçoit réellement, et il ne conserve aucune donnée personnelle.

### 3. Qualité des données

La part de commandes écartées à la lecture ou à la traduction (modalité inconnue, valeur absente : déjà comptées et journalisées par `OrderRecordValidator` et `ErpOrderTranslator`) devient la jauge `orders_rejected_ratio`. Une hausse soudaine signale un changement de format de l'ERP avant que le modèle ne soit touché.

### 4. Performance réelle : décision différée

Calculer rappel, précision et AUC en production exige les **livraisons réalisées**, inaccessibles ([ADR-0012](ADR-0012-cible-express-regle-metier-erp.md)). Le jour où elles le deviennent, `ModelEvaluator` ([ADR-0007](ADR-0007-suivi-experiences-mlflow.md)) sera réutilisé sur une fenêtre dont les résultats sont connus, publié par un nouvel adaptateur `DriftReporter`. Rien n'est construit d'avance (YAGNI).

```mermaid
flowchart LR
    ERP[(MongoDB<br/>commandes ERP)] -->|OrderRepository| DM[DriftMonitor<br/>scripts/monitor_model.py]
    REF[(reference_profile.json<br/>du modèle servi)] --> DM
    DM --> PR[PrometheusDriftReporter<br/>port 9101]
    DM --> ML[MlflowDriftReporter<br/>expérience monitoring]
    DM --> LG[LogDriftReporter<br/>JSON, ADR-0016]
    API[API : decision, probabilité] -->|ADR-0014| PROM[Prometheus]
    PR --> PROM
    PROM --> GRAF[Grafana<br/>PSI par variable, taux de oui,<br/>alertes]
    GRAF -->|alerte| HUM[Décision humaine :<br/>enquête, réentraînement ADR-0013]
```

### Que fait-on d'une alerte ?

**Rien d'automatique.** Le cours demande une validation manuelle avant toute montée de version, et l'[ADR-0013](ADR-0013-orchestration-reentrainement.md) refuse déjà la promotion automatique. Une alerte déclenche une enquête (changement réel du métier ? problème de l'ERP ?), puis éventuellement un réentraînement et une nouvelle version déployée en Blue / Green ([ADR-0004](ADR-0004-strategie-deploiement-blue-green.md)).

## Conséquences

- On détecte les changements de population et de comportement du modèle **avant** que des plaintes métier ne les révèlent ; le tableau de bord complète celui de la santé de l'API avec la santé du modèle.
- **Limite majeure** : une dérive des données n'est pas une baisse de performance, et l'absence de dérive ne prouve pas que le modèle soit bon (il apprend une règle, [ADR-0012](ADR-0012-cible-express-regle-metier-erp.md)). Il faut le dire à l'oral et ne jamais présenter ces métriques comme une mesure de qualité.
- La fenêtre de production est celle de l'**ERP**, pas celle des appels à l'API : si les clients envoient des valeurs hors ERP, seule la dérive des prédictions (section 2) le montre. Capturer les entrées de `POST /v1/predictions` est écarté pour l'instant (données de clients, volume, RGPD).
- Les modèles déjà publiés n'ont pas de profil : le moniteur journalise « pas de profil de référence » et n'émet rien tant qu'une version avec profil n'est pas servie.
- Le profil est calculé sur le jeu d'entraînement : il suit le même découpage que `ModelTrainer`, donc une seule place à modifier si la préparation des variables change.
- Un nouveau script et quelques classes, mais **aucune dépendance supplémentaire** pour le calcul (numpy et pandas suffisent) ; dans l'image de l'API, seul le calcul des jauges de prédiction ajoute du code, le moniteur tourne dans l'environnement d'entraînement.
- **Non vérifié :** les seuils PSI, la fenêtre de 7 jours, le seuil de 10 points et le minimum de 500 commandes sont des hypothèses à confronter aux premières mesures.

## État de la mise en œuvre (08/12/2026)

Implémenté et testé ; l'exécution contre une vraie base MongoDB et l'envoi vers MLflow/Prometheus **n'ont pas été éprouvés** ici (adaptateurs testés avec des doublures, Prometheus avec registre dédié).

- Profil de référence : `ReferenceProfileBuilder` à l'entraînement, publié avec le modèle (`reference_profile.json`, empreinte SHA-256 dans le manifeste, vérifiée à la lecture ; une version antérieure sans profil renvoie `None`).
- `DriftCalculator` : PSI (plancher 0,0001, seuils 0,10 / 0,25) pour toutes les variables, valeurs inconnues regroupées sous `__autre__`.
- **Écart avec la décision : le KS est une approximation sur les tranches (déciles) du profil**, pas sur les valeurs brutes, puisque le profil ne conserve pas le jeu d'entraînement.
- `DriftMonitor` (minimum 500 commandes, fenêtre 7 jours, aucune action automatique) et trois `DriftReporter` : journal, Prometheus (jauges `model_drift_*`, `orders_rejected_ratio`), MLflow (expérience `livraison-express-monitoring`).
- Lancement : `python scripts/monitor_model.py --every-hours 24 --metrics-port 9101 --tracking`.
- Règles d'alerte : `monitoring/alerts.yml` (groupe `model-drift`, dont l'écart du taux de « oui » prédit).

## Critères de réexamen

- Les livraisons réalisées deviennent accessibles : ajouter la mesure de performance réelle (section 4) et recalibrer les seuils de dérive sur de vrais écarts de performance.
- Les faux positifs submergent l'équipe (trop d'alertes) : relever les seuils ou réduire le nombre de variables suivies.
- Besoin de rapports d'analyse approfondis à destination du métier : adopter Evidently (option C) en complément, pas en remplacement des jauges.
- L'API est appelée avec des données très différentes de l'ERP : décider, avec la séance RGPD, d'un échantillon anonymisé des entrées.

Related: [ADR-0002](ADR-0002-stockage-artefacts-modele.md) · [ADR-0004](ADR-0004-strategie-deploiement-blue-green.md) · [ADR-0007](ADR-0007-suivi-experiences-mlflow.md) · [ADR-0011](ADR-0011-source-donnees-postgresql-mongodb.md) · [ADR-0012](ADR-0012-cible-express-regle-metier-erp.md) · [ADR-0013](ADR-0013-orchestration-reentrainement.md) · [ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) · [ADR-0015](ADR-0015-monitoring-traces-opentelemetry-tempo.md) · [ADR-0016](ADR-0016-monitoring-logs-json-loki.md) · [Architecture](../architecture.md) · [Journal](../journal/2026-12-08-seance-7-monitoring.md) · [Index](../../INDEX.md)
