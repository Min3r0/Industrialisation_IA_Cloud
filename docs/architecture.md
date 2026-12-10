---
title: Architecture de l'application (notebook → API)
date: 2026-10-06
tags: [architecture, solid, clean-code, fastapi, securite, azure, mlflow, seance-1, seance-2]
aliases: [Architecture]
---

# Architecture de l'application (notebook → API)

Transformation du notebook `project_test_v1_final_final2.ipynb` en application FastAPI respectant le contrat [openapi.yml](../openapi.yml) (opérations `x-session: 1` ; aucune nouvelle opération en séance 2, consacrée au déploiement et à la sécurité).

## Vue d'ensemble

```mermaid
flowchart LR
    Client -->|HTTP| SEC[api/security<br/>require_role : clé d'API · rôle · rate limit]
    Client -->|sondes publiques| H[api/routers/health]
    SEC --> API[api/routers<br/>orders · predictions]
    SEC --> AS[services/AuthService]
    AS --> KSP{{abstractions/ApiKeyStore}}
    SEC --> RLP{{abstractions/RateLimiter}}
    KSP -.implémente.- ENV[infrastructure/env<br/>EnvApiKeyStore]
    RLP -.implémente.- SW[infrastructure/memory<br/>SlidingWindowRateLimiter]
    API --> OS[services/OrderService]
    API --> PS[services/PredictionService]
    OS --> OSP{{abstractions/OrderStore}}
    PS --> LM[LoadedModel]
    APP[api/app.py<br/>composition root] --> MRP{{abstractions/ModelRepository}}
    MRP --> LM
    OSP -.implémente.- SQL[infrastructure/sqlite<br/>SqliteOrderStore]
    OSP -.implémente.- MEM[infrastructure/memory<br/>InMemoryOrderStore]
    MRP -.implémente.- FS[infrastructure/filesystem<br/>FileModelRepository]
    TRAIN[scripts/train.py<br/>composition root entraînement] --> DS[ml/dataset]
    TRAIN --> MT[ml/ModelTrainer]
    MT --> PF[ml/PipelineFactory]
    MT --> SP[ml/TrainTestSplitter]
    MT --> EV[ml/ModelEvaluator]
    MT --> ETP{{abstractions/ExperimentTracker}}
    ETP -.implémente.- MLF[infrastructure/tracking<br/>MlflowExperimentTracker]
    ETP -.implémente.- NUL[infrastructure/tracking<br/>NullExperimentTracker]
    PS --> FF[ml/feature_frame]
    SP --> FF
    TRAIN --> MRP
    CHK[scripts/check_orders_source.py] --> ORP{{abstractions/OrderRepository}}
    ORP -.implémente.- MGR[infrastructure/mongo<br/>MongoOrderRepository]
    ORP -.implémente.- MER[infrastructure/memory<br/>InMemoryOrderRepository]
    MGR --> MAP[infrastructure/mongo<br/>OrderDocumentMapper]
    MAP --> VAL[domain/OrderRecordValidator]
    TRAIN --> ORP
    TRAIN --> EDB[ml/ErpTrainingDataBuilder]
    EDB --> TRL[domain/ErpOrderTranslator]
    EDB --> RUL[domain/ExpressEligibilityRule]
```

## Arborescence

```text
src/express_delivery/
├── config.py                  # Settings (API), TrainingSettings, ObservabilitySettings, MongoSettings : une classe par consommateur
├── domain/                    # Objets métier purs : Order, PredictionResult, ModelMetadata, FEATURE_COLUMNS
│   ├── security.py            #   Role, ApiKey, empreinte SHA-256      → ADR-0006
│   ├── order_record.py        #   OrderRecord (commande ERP), OrderPeriod [début, fin[ → ADR-0011
│   ├── order_validation.py    #   OrderRecordValidator : contrat de données des commandes ERP → ADR-0011
│   ├── order_translation.py   #   ErpOrderTranslator : modalités et échelle ERP → domaine → ADR-0012
│   ├── express_eligibility.py #   ExpressEligibilityRule, EligibilityCriteria : étiquette express_eligible → ADR-0012
│   └── model_card.py          #   ModelCard (cellule 55, GET /v1/model)
├── abstractions/              # Ports (ABC) : OrderStore, PredictionStore, OrderRepository, ModelRepository, ApiKeyStore, RateLimiter, ExperimentTracker, MetricsRecorder, Tracer, DriftReporter
├── infrastructure/            # Adaptateurs concrets
│   ├── sqlite/                #   SqliteDatabase (connexions, schéma), SqliteOrderStore, SqlitePredictionStore → ADR-0001
│   ├── memory/                #   InMemoryOrderStore, InMemoryPredictionStore, InMemoryOrderRepository (tests), SlidingWindowRateLimiter → ADR-0005
│   ├── mongo/                 #   MongoOrderRepository, OrderDocumentMapper, open_mongo_order_repository → ADR-0011
│   ├── env/                   #   EnvApiKeyStore (API_KEYS, Key Vault en prod) → ADR-0006
│   ├── filesystem/            #   FileModelRepository     → ADR-0002
│   ├── monitoring/            #   Prometheus, OpenTelemetry, journaux JSON, rapports de dérive → ADR-0014 à 0017
│   └── tracking/              #   MlflowExperimentTracker, NullExperimentTracker → ADR-0007
├── ml/                        # Données et entraînement (cellules 8 à 29 du notebook) → ADR-0007
│   ├── dataset.py             #   génération, contrôle qualité, nettoyage
│   ├── feature_frame.py       #   commandes → DataFrame (entraînement et prédiction)
│   ├── pipeline_factory.py    #   PipelineFactory : prétraitement + régression logistique
│   ├── splitter.py            #   TrainTestSplitter : X/y puis train/test stratifié
│   ├── evaluator.py           #   ModelEvaluator : 5 métriques
│   └── trainer.py             #   ModelTrainer : orchestre les précédents + ExperimentTracker
├── composition/               # Composition root partagée de l'entraînement (build_tracker, build_trainer, publish_model)
├── services/                  # Cas d'usage : OrderService, PredictionService (cellules 34 et 46, historique), AuthService
└── api/                       # FastAPI : schémas, erreurs, security (require_role), routes, composition root
scripts/train.py               # Composition root de l'entraînement : trace dans MLflow et publie une version
scripts/create_api_key.py      # Génère une clé d'API et son entrée API_KEYS (empreinte)
scripts/check_orders_source.py # Vérifie la connexion MongoDB et résume les commandes lues (ADR-0011)
scripts/retrain.py             # Réentraînement planifié sur l'ERP (ADR-0013)
scripts/monitor_model.py       # Surveillance de la dérive (ADR-0017)
tests/                         # 212 tests (+2 d'intégration MongoDB) : contrat OpenAPI complet, sécurité, ML, MLflow, OrderRepository, dérive
```

## Correspondance notebook → application

| Cellule(s) | Élément du notebook | Module de l'application |
|---|---|---|
| 3, 5 | Constantes, `ARTIFACTS_DIR`, `MODEL_VERSION` | `config.py` (variables d'environnement) |
| 8 | `generate_orders_dataset` | `ml/dataset.py` |
| 14 | `validate_dataset` | `ml/dataset.py` (règles en table) |
| 18 | `clean_orders_data` | `ml/dataset.py` |
| 20 | `FEATURE_COLUMNS`, `NUMERIC_FEATURES`… | `domain/features.py` |
| 22 | Split stratifié | `ml/splitter.py` (`TrainTestSplitter`) |
| 23-24 | Pipeline de prétraitement + modèle | `ml/pipeline_factory.py` (`PipelineFactory`) |
| 25-29 | Entraînement, métriques | `ml/trainer.py` (`ModelTrainer`), `ml/evaluator.py` (`ModelEvaluator`) |
| — | Suivi MLflow (`mlflow.db`, `mlruns/`) | `infrastructure/tracking/mlflow_tracker.py` ([ADR-0007](adr/ADR-0007-suivi-experiences-mlflow.md)) |
| 33-35 | `predict_order_eligibility`, seuil | `services/prediction_service.py` + `POST /v1/predictions` |
| 40 | Tests fonctionnels de prédiction | `tests/test_prediction_service.py`, `tests/test_api.py` |
| 42-44 | Sauvegarde / rechargement joblib | `infrastructure/filesystem/model_repository.py` |
| — | Collecte des commandes | `services/order_service.py` + `POST/GET /v1/orders` |
| 46, 51 | Batch | `PredictionService.predict_many` + `POST /v1/predictions/batch` (un seul appel au modèle) |
| — | Historique des prédictions | `PredictionStore` (`SqlitePredictionStore`) + `GET /v1/predictions/{order_id}` |
| 48 | Flux temps réel | Séance 5-6 |
| 55 | Model card | `domain/model_card.py` + `GET /v1/model` |
| 12, 31, 54 | Graphiques exploratoires | Non repris (expérimentation, YAGNI) |

## Principes SOLID appliqués

- **S — Responsabilité unique** : une classe = une raison de changer (`SqliteOrderStore` ne fait que persister, `PredictionService` ne fait que prédire, les routes ne font que traduire HTTP ↔ service).
- **O — Ouvert/fermé** : ajouter PostgreSQL, MLflow ou S3 = ajouter une classe dans `infrastructure/`, sans modifier services ni routes.
- **L — Substitution de Liskov** : la même suite `tests/test_order_store.py` tourne sur `InMemoryOrderStore` et `SqliteOrderStore` ; `tests/test_order_repository.py` sur `InMemoryOrderRepository` et `MongoOrderRepository`.
- **I — Ségrégation des interfaces** : deux ports courts et séparés (commandes / modèle) plutôt qu'un « repository » fourre-tout.
- **D — Inversion des dépendances** : services et API dépendent des ABC ; seuls les composition roots (`api/app.py`, `main.py`, `composition/`, `scripts/`) instancient les classes concrètes ; `ml/` et `services/` n'importent jamais `infrastructure/` (corrigé le 10/12 : `ml/training_setup.py` est devenu `composition/training.py`).
- **Sécurité (séance 2)** : la politique d'accès (`Role.USER` sur `/v1/*`, sondes publiques) est déclarée une seule fois dans `create_app` ; les routes ne savent rien de l'authentification (S) ; changer de source de clés ou de limiteur = nouvelle implémentation d'un port (O, D).
- **Entraînement (26/10, ADR-0007)** : une classe par étape (`PipelineFactory`, `TrainTestSplitter`, `ModelEvaluator`) orchestrées par `ModelTrainer`, qui reçoit tout au constructeur (D) ; le suivi passe par le port `ExperimentTracker` : MLflow en vrai, `NullExperimentTracker` ou une doublure en test (L, O).
- **Source de données (29/10, ADR-0011)** : port de **lecture** `OrderRepository` (`get`, `get_all`) séparé de `OrderStore` (I) ; `MongoOrderRepository` interroge, `OrderDocumentMapper` convertit, `OrderRecordValidator` contrôle, `open_mongo_order_repository` gère la connexion (S) ; le dépôt reçoit la collection ouverte (D) ; les erreurs du pilote deviennent `OrderSourceError` pour ne pas exposer pymongo aux appelants.
- **Données d'entraînement ERP (17/11, ADR-0012)** : `ErpOrderTranslator` (traduction), `ExpressEligibilityRule` (étiquette) et `ErpTrainingDataBuilder` (assemblage) ont chacun une seule raison de changer (S) ; les seuils métier sont dans `EligibilityCriteria`, remplaçables sans toucher la règle (O) ; `ModelTrainer`, l'API et `openapi.yml` ne changent pas ; `scripts/train.py` reste le seul endroit qui choisit la source (D).
- **Orchestration (20/11, ADR-0013)** : `RetrainingPipeline` ne connaît ni MongoDB ni scikit-learn : source, publication, vérification d'existence et horloge sont injectées (D) ; une seule raison de changer par étape (S) ; `composition/training.py` partage la construction de l'entraîneur et la publication du modèle entre `train.py` et `retrain.py` (DRY).
- **Audit du 10/12 (clean code)** : `Settings` (18 champs) découpé en `Settings`, `TrainingSettings` et `ObservabilitySettings` : chaque composant ne reçoit que sa configuration (S, I) ; `DriftPolicy` regroupe fenêtre et minimum de la surveillance comme `RetrainingPolicy` (S) ; paramètres optionnels des constructeurs nommés obligatoirement (`*`) ; `SqliteDatabase` partagé par les deux stockages SQLite (DRY) ; docstrings complètes, pylint 10/10.
- **DRY** : la liste des variables n'existe qu'une fois (`domain/features.py`) et la conversion commande → DataFrame aussi (`ml/feature_frame.py`) ; **YAGNI** : pas de Model Registry tant qu'une seule machine sert le modèle (ADR-0002, ADR-0020).

## Éléments à industrialiser (tableau de la cellule 63)

| Élément | Séance | Solution technique retenue |
|---|---|---|
| Collecte de données | 1 | `POST /v1/orders` → `OrderService` → `SqliteOrderStore` ([ADR-0001](adr/ADR-0001-stockage-commandes-clients.md)) |
| Exposition d'une fonction de prédiction | 1 | FastAPI `POST /v1/predictions`, contrat OpenAPI vérifié par les tests |
| Entraînement du modèle | 1 & 26/10 | `scripts/train.py` (séparé du service) → `ModelTrainer`, runs tracés dans MLflow ([ADR-0007](adr/ADR-0007-suivi-experiences-mlflow.md)) |
| Prédiction à l'aide du modèle | 1 | `PredictionService` + modèle chargé au démarrage via `FileModelRepository` ([ADR-0002](adr/ADR-0002-stockage-artefacts-modele.md)) |
| Environnement (dev → test → prod) | 1 & 3 | Configuration par variables d'environnement (`APP_ENV`, `MODEL_VERSION`, `DATABASE_PATH`, `MODELS_DIR`, `PREDICTION_THRESHOLD`, `AUTH_ENABLED`, `API_KEYS`, `RATE_LIMIT_PER_MINUTE`, `EXPOSE_DOCS`) |
| Plateforme et hébergement | 2 | Azure (France Central), Azure Container Apps ([ADR-0003](adr/ADR-0003-hebergement-plateforme-deploiement.md)) |
| Stratégie de déploiement | 2 | Blue / Green par révisions Container Apps ([ADR-0004](adr/ADR-0004-strategie-deploiement-blue-green.md)) |
| Sécurité des entrées/sorties | 2 | API Management, VNet + endpoints privés, rate limiting applicatif ([ADR-0005](adr/ADR-0005-securite-entrees-sorties.md)) |
| Sécurité de l'accès à la donnée | 2 | Clé d'API + rôles, empreintes dans Key Vault, identité managée ([ADR-0006](adr/ADR-0006-securite-acces-donnee.md)) |

## Architecture cible de production (séance 2)

```mermaid
flowchart LR
    C[Clients] -->|HTTPS + X-API-Key| APIM[Azure API Management]
    APIM --> LB{Container Apps<br/>répartition du trafic}
    LB -->|100 %| BLUE[Révision blue vN]
    LB -.->|0 % puis 100 %| GREEN[Révision green vN+1]
    BLUE & GREEN --> PG[(PostgreSQL<br/>endpoint privé)]
    BLUE & GREEN --> AF[(Azure Files<br/>modèles, lecture seule)]
    BLUE & GREEN --> KV[(Key Vault<br/>API_KEYS)]
    ACR[(Container Registry privé)] --> BLUE & GREEN
```

## Observabilité (séance 7 : code implémenté et testé, pile Docker non lancée)

Trois signaux, une interface (Grafana), une instrumentation neutre vis-à-vis du fournisseur. Chaque brique passe par un port, comme l'`ExperimentTracker` ([ADR-0007](adr/ADR-0007-suivi-experiences-mlflow.md)) : le code métier ne connaît ni Prometheus, ni OpenTelemetry, ni Loki.

```mermaid
flowchart LR
    API[API FastAPI] -->|/metrics, port interne| PROM[(Prometheus<br/>ADR-0014)]
    API -->|OTLP| ALLOY[Grafana Alloy]
    API -->|stdout JSON| ALLOY
    ALLOY --> TEMPO[(Tempo<br/>ADR-0015)]
    ALLOY --> LOKI[(Loki<br/>ADR-0016)]
    MON[scripts/monitor_model.py<br/>ADR-0017] -->|jauges de dérive| PROM
    MON -->|runs| MLF[(MLflow)]
    PROM & TEMPO & LOKI --> GRAF[Grafana]
```

| Signal | Solution | ADR |
|---|---|---|
| Métriques (SLI/SLO, rollback) | Prometheus + Grafana | [0014](adr/ADR-0014-monitoring-metriques-prometheus-grafana.md) |
| Traces | OpenTelemetry + Grafana Tempo | [0015](adr/ADR-0015-monitoring-traces-opentelemetry-tempo.md) |
| Logs | JSON structuré + Grafana Loki | [0016](adr/ADR-0016-monitoring-logs-json-loki.md) |
| Performance du ML | Dérive PSI/KS, Prometheus, MLflow | [0017](adr/ADR-0017-monitoring-performance-ml-derive.md) |

## Coûts et données personnelles (séance 8)

- **Coûts** ([ADR-0018](adr/ADR-0018-estimation-des-couts.md)) : Azure conservé ; budget de référence ≈ 147 $ par mois en production à 10 requêtes par seconde ; API Management est le premier poste ; pile de monitoring déportée sur un VPS (proposition).
- **Données personnelles** ([ADR-0019](adr/ADR-0019-donnees-personnelles-architecture.md)) : aucune donnée directe ; `order_id` (pseudonyme) et adresse IP sont les deux points sensibles ; ils ne sortent jamais du périmètre d'ingestion ; cloisonnement des commandes par `key_id`, conservation de 12 mois (à implémenter).

## Lancer l'application

```bash
pip install -e ".[dev]"
python scripts/train.py --version 1.1.0     # trace le run dans MLflow et publie artifacts/models/1.1.0
mlflow ui --backend-store-uri sqlite:///mlflow.db   # http://localhost:5000 : comparer les runs
uvicorn express_delivery.main:app --reload  # http://localhost:8000/docs
pytest                                      # 68 tests
```

Related: [ADR-0001](adr/ADR-0001-stockage-commandes-clients.md) · [ADR-0002](adr/ADR-0002-stockage-artefacts-modele.md) · [ADR-0003](adr/ADR-0003-hebergement-plateforme-deploiement.md) · [ADR-0004](adr/ADR-0004-strategie-deploiement-blue-green.md) · [ADR-0005](adr/ADR-0005-securite-entrees-sorties.md) · [ADR-0006](adr/ADR-0006-securite-acces-donnee.md) · [ADR-0007](adr/ADR-0007-suivi-experiences-mlflow.md)
