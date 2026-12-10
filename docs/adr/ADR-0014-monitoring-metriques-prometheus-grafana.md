---
title: ADR-0014 — Solution de monitoring : métriques (Prometheus + Grafana)
date: 2026-12-08
tags: [adr, architecture, monitoring, observabilite, metriques, prometheus, grafana, slo, seance-7]
aliases: [ADR-0014, Monitoring métriques, Prometheus, Grafana, SLI SLO]
status: Accepté
---

# ADR-0014 — Solution de monitoring : métriques (Prometheus + Grafana)

**Status :** Accepté et implémenté (voir « État de la mise en œuvre »)
**Date :** 08/12/2026
**Séance :** 7 (« Observabilité, monitoring »). Dans le tableau du cours #7 cet ADR porte le n° 0008 ; la numérotation du projet continue après l'[ADR-0013](ADR-0013-orchestration-reentrainement.md).
Fait partie d'un ensemble : [ADR-0015 — traces](ADR-0015-monitoring-traces-opentelemetry-tempo.md) · [ADR-0016 — logs](ADR-0016-monitoring-logs-json-loki.md) · [ADR-0017 — performance du ML](ADR-0017-monitoring-performance-ml-derive.md)

## Contexte

Le cours #7 distingue trois outils d'observation : **métriques** (précision faible, volume faible, alertes et tendances), **traces** et **journaux**. Une métrique est une série temporelle numérique (jauge, compteur, histogramme) : elle dit *que* quelque chose va mal, pas *pourquoi*.

Ce qui existe aujourd'hui :

- deux sondes, `/health` (vivacité) et `/health/ready` (disponibilité), utilisées par l'orchestrateur ([ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md)) ;
- la latence de chaque prédiction (`latency_ms`) dans la réponse, mais **nulle part agrégée** ;
- des critères de rollback Blue / Green chiffrés ([ADR-0004](ADR-0004-strategie-deploiement-blue-green.md)) : taux de 5xx > 1 %, latence p95 > 500 ms. **Aucun outil ne les mesure** ;
- l'[ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md) annonçait « Log Analytics (+ Application Insights en séance 7) » sans trancher.

Contraintes :

- le contrat `openapi.yml` est vérifié par les tests : **aucune route ne doit s'ajouter** à l'API publique ;
- les endpoints techniques ne sont jamais exposés au public ([ADR-0005](ADR-0005-securite-entrees-sorties.md)) ;
- l'image reste minimale et ses dépendances sont verrouillées avec empreintes ([ADR-0009](ADR-0009-conteneurisation-image-docker.md), [ADR-0010](ADR-0010-integration-continue-github-actions.md)) : toute bibliothèque ajoutée est un coût ;
- uvicorn tourne avec **un seul processus** par réplique (`ENTRYPOINT` du Dockerfile, pas de `--workers`) : le mode multi-processus de la bibliothèque cliente n'est pas nécessaire ;
- l'application ne doit pas connaître l'outil de collecte (principes D et O de SOLID) ;
- on veut changer de fournisseur sans réécrire le code métier (image OCI portable, [ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md)).

## Options considérées

| Option | Avantage | Inconvénient |
|---|---|---|
| A. Rien (sondes seules) | Aucun coût | Critères de rollback inmesurables ; pas d'alerte ; aucune tendance |
| B. **Prometheus + Grafana** | Solution du cours ; standard du marché ; modèle *pull* (l'application n'a aucune adresse à connaître) ; langage de requête (PromQL) pour p95, taux d'erreur, budget d'erreur ; alertes ; même interface Grafana pour traces et logs (ADR-0015, 0016) | Deux composants à exploiter ; stockage local à dimensionner |
| C. Azure Monitor / Application Insights | Managé, déjà dans l'écosystème Azure | Dépendance au fournisseur ; coût à l'ingestion ; autre outil que celui du cours ; interface différente de celle des traces et logs retenus |
| D. Métriques poussées par le collecteur OpenTelemetry seul | Un seul agent pour tout | Le cours cite Prometheus ; PromQL et les alertes sont mieux outillés côté Prometheus ; OpenTelemetry reste utile pour les traces (ADR-0015) |

## Décision

**Option B : Prometheus (collecte, stockage, règles d'alerte) + Grafana (tableaux de bord).**

### Ce qu'on mesure

Quatre SLI courants du cours, dérivés de **trois** SLO seulement (le cours met en garde : trop de SLO, ou des SLO sans impact utilisateur, font perdre la priorité) :

| SLI (indicateur) | Calcul | SLO (objectif, hypothèse à valider) |
|---|---|---|
| Disponibilité | requêtes non 5xx / requêtes totales | **≥ 99,5 %** sur 30 jours glissants |
| Latence | p95 de `http_request_duration_seconds` sur `POST /v1/predictions` | **< 200 ms** (exemple du cours ; la latence du modèle seul reste à mesurer) |
| Erreurs logicielles | requêtes 5xx / requêtes totales | **< 1 %** sur 5 min (même seuil que le rollback de l'ADR-0004) |
| Débit | requêtes par minute | Aucun SLO : indicateur de contexte seulement |

- **Budget d'erreur** : 99,5 % sur 30 jours = 0,5 % de 43 200 min, soit **216 min (3 h 36)** d'indisponibilité tolérée par mois.
- **SLA : aucun.** Il n'existe pas de contrat client ; les SLO sont des objectifs internes. Le jour où un SLA est signé, il devra être moins ambitieux que les SLO.
- Les critères de rollback de l'ADR-0004 deviennent des **règles d'alerte** (5xx > 1 %, p95 > 500 ms sur la révision *green*, sonde de disponibilité ≠ 200).

### Métriques exposées par l'API

| Métrique | Type | Étiquettes | Usage |
|---|---|---|---|
| `http_requests_total` | compteur | `method`, `route`, `status`, `app_version` | débit, disponibilité, 5xx |
| `http_request_duration_seconds` | histogramme (seaux : 0,05 · 0,1 · **0,2** · 0,5 · 1 · 2 s) | `method`, `route`, `app_version` | p95 ; le seau 0,2 s existe parce que le SLO est de 200 ms |
| `predictions_total` | compteur | `decision` (`oui`/`non`), `model_version` | taux de « oui » (ADR-0017) |
| `prediction_probability` | histogramme | `model_version` | dérive des prédictions (ADR-0017) |
| `rate_limited_total` | compteur | — | refus 429 (ADR-0005) |
| `model_info` | jauge à 1 | `model_version`, `app_version` | savoir quelle version sert quoi, comparer *blue* et *green* |

Règles de nommage et de cardinalité :

- l'étiquette `route` est le **modèle de route** (`/v1/orders/{order_id}`), jamais le chemin réel : un identifiant de commande en étiquette créerait une série par commande ;
- aucune étiquette ne contient de donnée personnelle ni d'identifiant de client ([ADR-0006](ADR-0006-securite-acces-donnee.md)) ;
- `app_version` permet de comparer la révision *blue* et la révision *green* de l'[ADR-0004](ADR-0004-strategie-deploiement-blue-green.md).

### Architecture

```mermaid
flowchart LR
    subgraph API[API FastAPI · réplique]
        MW[Middleware de mesure<br/>MetricsMiddleware] --> REG[(Registre<br/>de métriques)]
        EXP[Exposeur /metrics<br/>port interne 9100]
        REG --> EXP
    end
    PROM[Prometheus<br/>scrape toutes les 15 s] -->|pull, réseau privé| EXP
    PROM --> RULES{{Règles d'alerte<br/>SLO + critères ADR-0004}}
    PROM --> GRAF[Grafana<br/>tableaux de bord]
    RULES -->|alerte| OPS[Responsable de la mise en production]
    SYS[Plateforme : CPU, mémoire,<br/>répliques, redémarrages] --> PROM
```

### Mise en œuvre (clean code)

1. **Port** `MetricsRecorder` (`abstractions/metrics_recorder.py`) : `record_request(method, route, status, seconds)`, `record_prediction(decision, probability, model_version)`, `record_rate_limited()`. Les services et le middleware ne connaissent que ce port.
2. **Adaptateurs** : `PrometheusMetricsRecorder` (`infrastructure/monitoring/`, bibliothèque `prometheus-client`) et `NullMetricsRecorder` (tests, dev sans surveillance) — même schéma que `ExperimentTracker` / `NullExperimentTracker` ([ADR-0007](ADR-0007-suivi-experiences-mlflow.md)).
3. **`MetricsMiddleware`** (`api/`) : seule classe qui mesure une requête HTTP (responsabilité unique) ; elle reçoit le port à la construction, le composition root `api/app.py` choisit l'implémentation.
4. **Exposition sur un port interne** (9100, jamais publié par l'ingress ni par `docker-compose`) via le serveur HTTP de `prometheus-client`. Conséquences : pas de route en plus dans le contrat OpenAPI, pas de clé d'API à gérer pour Prometheus, `/metrics` n'est pas joignable depuis Internet ([ADR-0005](ADR-0005-securite-entrees-sorties.md)).
5. **Configuration** par variables d'environnement : `METRICS_ENABLED` (défaut `false` en dev, `true` en test et prod), `METRICS_PORT` (défaut 9100).
6. **Dépendance optionnelle** : extra `monitoring` dans `pyproject.toml`, verrouillé avec empreintes comme le reste ; elle n'est importée qu'à la construction de `PrometheusMetricsRecorder`.
7. **Métriques système** : fournies par la plateforme en production (CPU, mémoire, nombre de répliques, redémarrages) ; en local, `docker stats` ou cAdvisor si besoin. L'application ne mesure pas son matériel.
8. **Environnement local** : `docker-compose.monitoring.yml` (Prometheus, Grafana, et les composants des ADR-0015 et 0016) pour démontrer le tableau de bord ; Prometheus et Grafana n'y publient leurs ports que sur `127.0.0.1`.

## Conséquences

- Les critères de rollback de l'ADR-0004 deviennent **mesurables et automatisables** (alerte sur la révision *green* pendant la fenêtre d'observation de 30 min).
- Un tableau de bord « santé de l'API » suffit pour la soutenance : disponibilité sur 30 jours et budget d'erreur restant, p95, 5xx, débit, version servie.
- Le matériel (CPU, mémoire, stockage, redémarrages) n'est pas mesuré par l'application : le cours le range dans l'observabilité *hardware*, que la plateforme fournit déjà ; Prometheus ne fait que la collecter pour l'afficher à côté des métriques applicatives.
- **Non vérifié :** les SLO ci-dessus sont des **hypothèses** à confronter à une charge réelle (le code est testé, pas la charge). Les seaux de l'histogramme devront être ajustés après mesure.
- Coût : Prometheus et Grafana à exploiter (ou à héberger en service managé), rétention à fixer (15 jours par défaut de Prometheus, suffisante pour les alertes ; les tendances longues demandent un stockage distant).
- Les étiquettes `app_version` et `model_version` doublent les séries pendant un Blue / Green : acceptable pour deux révisions.

## État de la mise en œuvre (08/12/2026)

Implémenté (optionnel, 0,5 point) et testé en Python ; **la pile Docker n'a pas pu être lancée** (pas de Docker dans l'environnement de développement).

| Élément | Où | Vérifié |
|---|---|---|
| Port `MetricsRecorder` + `NullMetricsRecorder` | `abstractions/metrics_recorder.py` | tests |
| `PrometheusMetricsRecorder`, registre dédié, `/metrics` sur le port 9100 | `infrastructure/monitoring/prometheus_metrics.py` | tests (`importorskip`) |
| Middleware ASGI : route normalisée (`/v1/orders/{order_id}`, jamais le chemin brut), 429 compté | `api/monitoring.py` | tests |
| Instrumentation des prédictions (`predictions_total`, `prediction_probability`, `model_info`) | `services/prediction_service.py`, `api/app.py` | tests |
| `docker-compose.monitoring.yml`, `monitoring/prometheus.yml`, `alerts.yml`, tableau de bord Grafana | racine, `monitoring/` | syntaxe YAML/JSON seulement |

Écarts avec la décision : les sondes `/health*` sont **exclues** des SLI (elles ne reflètent pas l'usage réel) ; les *exemplars* ne sont pas implémentés.

> [!NOTE] Mise à jour du 10/12/2026 (audit de cohérence)
> Jusqu'à cette date, `prod.lock` et `test.lock` ne contenaient pas l'extra `monitoring` : l'image de production démarrait sans métriques, la CI sautait les tests du monitoring (`importorskip`) et pylint échouait (E0401). L'extra est maintenant verrouillé dans `prod.lock` et `test.lock` (pas de fichier `monitoring.lock` séparé : une seule liste de versions pour l'image) ; les tests du monitoring tournent en CI. `/metrics` reste servi sur le port interne 9100, pas par l'API : le test de contrat l'exclut explicitement.

## Critères de réexamen

- Le nombre de séries dépasse ce que supporte un Prometheus unique : stockage distant (Mimir) ou service managé.
- Plusieurs répliques ou plusieurs workers par réplique : passer au mode multi-processus de `prometheus-client`, ou à la collecte OpenTelemetry (option D).
- Un SLA est signé : revoir les SLO et déclarer l'objectif contractuel.
- L'hébergement bascule vers un fournisseur qui impose son outil (option C) : seul `PrometheusMetricsRecorder` est à remplacer.

Related: [ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md) · [ADR-0004](ADR-0004-strategie-deploiement-blue-green.md) · [ADR-0005](ADR-0005-securite-entrees-sorties.md) · [ADR-0007](ADR-0007-suivi-experiences-mlflow.md) · [ADR-0015](ADR-0015-monitoring-traces-opentelemetry-tempo.md) · [ADR-0016](ADR-0016-monitoring-logs-json-loki.md) · [ADR-0017](ADR-0017-monitoring-performance-ml-derive.md) · [Architecture](../architecture.md) · [Journal](../journal/2026-12-08-seance-7-monitoring.md) · [Index](../../INDEX.md)
