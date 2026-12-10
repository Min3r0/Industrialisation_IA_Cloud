---
title: ADR-0015 — Solution de monitoring : traces (OpenTelemetry + Grafana Tempo)
date: 2026-12-08
tags: [adr, architecture, monitoring, observabilite, traces, opentelemetry, tempo, grafana, seance-7]
aliases: [ADR-0015, Monitoring traces, OpenTelemetry, Tempo, Jaeger]
status: Accepté
---

# ADR-0015 — Solution de monitoring : traces (OpenTelemetry + Grafana Tempo)

**Status :** Accepté et implémenté (voir « État de la mise en œuvre »)
**Date :** 08/12/2026
**Séance :** 7. Dans le tableau du cours #7 cet ADR porte le n° 0009.
Ensemble : [ADR-0014 — métriques](ADR-0014-monitoring-metriques-prometheus-grafana.md) · [ADR-0016 — logs](ADR-0016-monitoring-logs-json-loki.md) · [ADR-0017 — performance du ML](ADR-0017-monitoring-performance-ml-derive.md)

## Contexte

Le cours #7 définit une **trace** comme une transaction qui traverse plusieurs services : on visualise le chemin d'exécution, la latence de chaque étape (diagramme de Gantt) et on repère les **goulots d'étranglement** (« bouchons »). Forces : corrélation de bout en bout, précision de l'ordre de la milliseconde. Limites : chaque service doit être instrumenté, le volume ingéré est important, le stockage et l'agrégation sont complexes.

Ce qui existe dans le projet :

- une chaîne de requête réelle : client → API Management → API FastAPI → stockage des commandes ([ADR-0005](ADR-0005-securite-entrees-sorties.md), [ADR-0001](ADR-0001-stockage-commandes-clients.md)) ;
- un traitement en plusieurs étapes, le réentraînement : lecture des commandes → contrôle de fraîcheur → publication de la version ([ADR-0013](ADR-0013-orchestration-reentrainement.md)), avec MongoDB, scikit-learn et MLflow ;
- la métrique de latence de l'[ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md), qui dit **qu'une requête est lente** mais pas **où** elle perd son temps.

Contraintes : le choix de l'outil de trace ne doit pas figer le code (D de SOLID) ; aucune donnée personnelle dans les traces ([ADR-0006](ADR-0006-securite-acces-donnee.md), RGPD en séance 8) ; le coût d'ingestion augmente avec le volume (le cours le souligne).

Honnêteté sur l'utilité : tant que l'API est un seul service avec une base, une trace apporte surtout le découpage **API → modèle → base**. Son intérêt grandit avec l'API Management devant, avec PostgreSQL en production et avec le pipeline de réentraînement ; c'est suffisant pour justifier la mise en place, pas pour la généraliser à chaque fonction.

## Options considérées

| Option | Avantage | Inconvénient |
|---|---|---|
| A. Pas de traces (métriques + logs seulement) | Rien à ajouter | Un p95 qui dépasse le SLO ne dit pas quelle étape est en cause |
| B. **OpenTelemetry (instrumentation) + Grafana Tempo (stockage)** | Instrumentation **neutre** (standard, protocole OTLP) : le code ne change pas si le stockage change ; Tempo s'interroge depuis **le même Grafana** que métriques et logs ; liens métrique → trace et log → trace ; stockage économe (index minimal, objets) | Tempo moins connu que Jaeger ; pas d'interface propre (c'est Grafana qui l'affiche) |
| C. OpenTelemetry + **Jaeger** | Outil cité par le cours (diagramme de Gantt, comparaison de traces) ; interface dédiée | Deuxième interface à côté de Grafana ; pas de lien natif avec les métriques et logs de la même interface |
| D. Application Insights (Azure) | Managé, traces de bout en bout dans Azure | Dépendance au fournisseur ; coût à l'ingestion ; autre interface que les métriques et logs retenus |

## Décision

**Option B : OpenTelemetry pour produire les traces, Grafana Tempo pour les stocker, Grafana pour les lire.** Jaeger (option C) reste le choix de repli : seul le stockage change, l'instrumentation est la même.

### Quoi tracer

```mermaid
flowchart LR
    C[Client] --> G[API Management]
    G --> S1["Span : POST /v1/predictions<br/>(automatique, FastAPI)"]
    S1 --> S2["Span : validation de l'entrée<br/>(automatique)"]
    S1 --> S3["Span : PredictionService.predict<br/>(manuel)"]
    S1 --> S4["Span : OrderStore.save<br/>(automatique : sqlite3 / PostgreSQL)"]
    R[scripts/retrain.py] --> R1["Span : retraining.run"]
    R1 --> R2["Span : lecture des commandes<br/>(pymongo automatique)"]
    R1 --> R3["Span : contrôle de fraîcheur"]
    R1 --> R4["Span : publication de la version"]
```

- **Spans automatiques** : requête HTTP entrante (`opentelemetry-instrumentation-fastapi`), accès à la base de commandes, appels MongoDB pendant le réentraînement.
- **Spans manuels** : un pour `PredictionService.predict` côté API ; un span englobant et trois spans d'étape pour le réentraînement (les trois étapes de l'[ADR-0013](ADR-0013-orchestration-reentrainement.md)). Pas de span par fonction : le cours rappelle le coût d'ingestion et la complexité d'agrégation.
- **Attributs** : `app.version`, `model.version`, `prediction.decision`, jamais le contenu d'une commande, jamais une clé d'API ni un `key_id` brut.
- **Corrélation avec les logs** : `trace_id` et `span_id` sont ajoutés à chaque ligne de journal ([ADR-0016](ADR-0016-monitoring-logs-json-loki.md)) ; l'**exemplar** de l'histogramme de latence ([ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md)) pointe vers la trace d'une requête lente. C'est le parcours du cours : alerte métrique → trace → logs enrichis.

### Mise en œuvre (clean code)

1. **Port** `Tracer` (`abstractions/tracing.py`) : `span(name, attributes) -> contexte`. Les services ne connaissent que ce port.
2. **Adaptateurs** : `OpenTelemetryTracer` (`infrastructure/monitoring/`) et `NullTracer` (tests, dev). Le middleware HTTP et `PredictionService` reçoivent le port par injection, comme `ExperimentTracker` ([ADR-0007](ADR-0007-suivi-experiences-mlflow.md)).
3. **Configuration par les variables standard OpenTelemetry**, sans réinventer de paramètres : `OTEL_SERVICE_NAME=express-delivery`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_TRACES_SAMPLER`, `OTEL_TRACES_SAMPLER_ARG`. Un seul interrupteur propre au projet : `TRACING_ENABLED`.
4. **Échantillonnage** : 100 % en dev et test ; en production, échantillonnage proportionnel à la racine (`parentbased_traceidratio`) à **10 %** au départ, pour limiter le volume ingéré (hypothèse à ajuster). Une trace déjà décidée par l'appelant (API Management) est respectée en entier.
5. **Collecteur** : l'application envoie en OTLP vers **Grafana Alloy** (ou un collecteur OpenTelemetry), qui relaie vers Tempo ; l'application ne connaît ni l'adresse de Tempo ni son protocole.
6. **Rétention** : 7 jours (hypothèse) : les traces servent au diagnostic récent, pas à l'archivage.
7. **Dépendances** : extra `monitoring` (déjà créé pour l'ADR-0014), verrouillées avec empreintes ; `opentelemetry-sdk`, l'exportateur OTLP et les instrumentations FastAPI, sqlite3 et pymongo. Importées seulement à la construction de `OpenTelemetryTracer`.

## Conséquences

- Une alerte de latence (ADR-0014) se prolonge en un clic vers la trace de la requête, puis vers ses logs : le diagnostic ne dépend plus de la lecture de milliers de lignes.
- Le **diagramme de Gantt** de Grafana remplace celui de Jaeger pour trouver le goulot (modèle, base, validation) ; les causes d'un bouchon du cours (matériel non adapté, mauvaise configuration, code, volume, absence de répartition de charge) deviennent des hypothèses vérifiables.
- Le réentraînement, aujourd'hui opaque (logs seulement), devient lisible étape par étape.
- Avec une base SQLite en dev, les spans de base de données sont peu parlants : leur valeur apparaîtra avec PostgreSQL ([ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md)).
- **Non vérifié :** l'impact de l'instrumentation sur la latence (SLO de 200 ms) devra être mesuré avant de l'activer en production.
- Coût : un composant de plus (Tempo + stockage objet) ; maîtrisé par l'échantillonnage et la rétention courte.

## État de la mise en œuvre (08/12/2026)

Implémenté et testé côté Python ; Tempo et Alloy **non lancés** (pas de Docker).

- Port `Tracer` + `NullTracer` (`abstractions/tracing.py`) ; `OpenTelemetryTracer` (`infrastructure/monitoring/otel_tracer.py`, imports paresseux, export OTLP/HTTP vers Alloy, `/health` exclu de l'instrumentation FastAPI).
- Spans manuels : `PredictionService.predict` (attributs `model.version`, `prediction.decision`) et `retraining.run` → `retraining.read_orders` → `retraining.publish` dans `RetrainingPipeline` (test d'ordre des spans).
- Activation : `TRACING_ENABLED=true` ; échantillonnage par `OTEL_TRACES_SAMPLER_ARG` (1.0 en local, 0.1 en production). Configuration : `monitoring/alloy.alloy`, `monitoring/tempo.yml`.
- Non testé de bout en bout : l'export réel vers Tempo.
- Mise à jour du 10/12/2026 : les paquets OpenTelemetry sont désormais dans `prod.lock` et `test.lock` (ils en étaient absents : traces impossibles dans l'image, tests sautés en CI). Le span `PredictionService.predict` couvre aussi les lots (`batch.size`).

## Critères de réexamen

- La production comporte plusieurs services appelant l'API (ou l'API en appelle d'autres) : généraliser la propagation du contexte et vérifier que chacun est instrumenté.
- Les équipes préfèrent l'interface Jaeger (comparaison de traces) : remplacer Tempo, sans toucher au code.
- Le volume ingéré devient coûteux : échantillonnage par la queue (*tail sampling*) pour garder toutes les traces en erreur ou lentes.
- Le fournisseur impose son outil (option D) : seul `OpenTelemetryTracer` est configuré autrement (exportateur), pas le code métier.

Related: [ADR-0013](ADR-0013-orchestration-reentrainement.md) · [ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) · [ADR-0016](ADR-0016-monitoring-logs-json-loki.md) · [ADR-0017](ADR-0017-monitoring-performance-ml-derive.md) · [ADR-0007](ADR-0007-suivi-experiences-mlflow.md) · [ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md) · [Architecture](../architecture.md) · [Journal](../journal/2026-12-08-seance-7-monitoring.md) · [Index](../../INDEX.md)
