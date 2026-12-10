---
title: ADR-0016 — Solution de monitoring : logs (journaux JSON + Grafana Loki)
date: 2026-12-08
tags: [adr, architecture, monitoring, observabilite, logs, loki, grafana, json, seance-7]
aliases: [ADR-0016, Monitoring logs, Loki, Journaux, ELK]
status: Accepté
---

# ADR-0016 — Solution de monitoring : logs (journaux JSON + Grafana Loki)

**Status :** Accepté et implémenté (voir « État de la mise en œuvre »)
**Date :** 08/12/2026
**Séance :** 7. Dans le tableau du cours #7 cet ADR porte le n° 0010.
Ensemble : [ADR-0014 — métriques](ADR-0014-monitoring-metriques-prometheus-grafana.md) · [ADR-0015 — traces](ADR-0015-monitoring-traces-opentelemetry-tempo.md) · [ADR-0017 — performance du ML](ADR-0017-monitoring-performance-ml-derive.md)

## Contexte

Le cours #7 présente le journal (log) comme un enregistrement textuel produit par un logiciel : riche en contexte, idéal pour trouver **l'origine** d'un problème, mais volumineux et coûteux à stocker et à interroger sans index. Il sert à comprendre l'exécution, trouver la cause d'une erreur, analyser des failles de sécurité et **auditer les accès** (qui a accès à quoi). Un analyste humain ne peut pas lire 5 To par an : il faut collecter, standardiser, indexer et chercher.

Le cours distingue trois formats : **structuré** (JSON : lisible par l'humain et la machine, mais coûteux en stockage), **semi-structuré** (`valeurA - valeurB - …` : moins coûteux, demande une norme) et **non structuré** (phrase libre : lisible par l'humain, inexploitable par la machine). Et il insiste : **ne pas surcharger les logs**.

État du projet :

- la bibliothèque standard `logging` est utilisée partout (`logger = logging.getLogger(__name__)`), avec `logging.basicConfig(level=logging.INFO)` dans `main.py` : **texte libre, sans trace, sans niveau configurable** (piste « niveau de log configurable » ouverte depuis la [comparaison avec la correction](../journal/2026-10-26-comparaison-correction.md)) ;
- règles déjà posées : aucune clé d'API ni secret dans les journaux, seul le `key_id` est journalisé ([ADR-0005](ADR-0005-securite-entrees-sorties.md), [ADR-0006](ADR-0006-securite-acces-donnee.md)) ; `MongoSettings.__repr__` masque l'URI ;
- le conteneur est en lecture seule et écrit ses logs sur la **sortie standard** (principe douze facteurs, [ADR-0009](ADR-0009-conteneurisation-image-docker.md)) ; `docker-compose.yml` limite déjà la rotation (10 Mo × 3 fichiers) ;
- l'[ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md) prévoyait **Log Analytics** pour la console du conteneur.

## Options considérées

| Option | Avantage | Inconvénient |
|---|---|---|
| A. Texte libre sur la sortie standard (existant) | Rien à faire | Non exploitable par une machine ; pas de `trace_id` ; recherche par `grep` |
| B. **Journaux JSON + Grafana Loki** (collecte par Grafana Alloy) | Loki n'indexe que des **étiquettes** (service, environnement, niveau) et stocke le texte compressé : peu de RAM et de disque, coût faible ; **même interface Grafana** que métriques et traces ; saut d'une ligne de log vers sa trace grâce au `trace_id` ; requêtes LogQL | Recherche en texte intégral plus lente qu'avec un index complet ; moins d'analytique que Elasticsearch |
| C. **Pile ELK** (Logstash, Elasticsearch, Kibana) | Outil du cours ; recherche en texte intégral et agrégations puissantes ; Logstash standardise (`grok`, `date`) des logs non structurés | Lourde (le cours limite Elasticsearch à 512 Mo de RAM pour le TP, sécurité désactivée) ; trois composants et une autre interface que Grafana |
| D. Azure Log Analytics seul | Déjà cité dans l'ADR-0003, managé, requêtes KQL | Dépendance au fournisseur ; coût à l'ingestion ; autre interface ; pas de lien natif avec les traces choisies |

## Décision

**Option B : journaux JSON structurés émis sur la sortie standard, collectés par Grafana Alloy (remplaçant de Promtail), stockés dans Loki, lus dans Grafana.**

### Format : JSON structuré, mais court

Le cours montre qu'une ligne trop riche coûte cher (149 octets par ligne à 1 ligne par milliseconde = 4,7 To par an, soit environ 1 440 $ par an de stockage S3 Standard). Notre règle : **une ligne par événement utile, pas une ligne par milliseconde**.

| Champ | Exemple | Obligatoire |
|---|---|---|
| `timestamp` | `2026-12-08T10:42:07.123Z` (UTC, ISO 8601) | oui |
| `service` | `express-delivery` | oui |
| `version` | `1.1.0` | oui |
| `level` | `INFO` | oui |
| `trace_id`, `span_id` | `4bf92f35…`, `00f067aa…` | oui si une trace est active |
| `message` | `Prédiction calculée` | oui |
| `method`, `route`, `status`, `duration_ms` | `POST`, `/v1/predictions`, `200`, `12.4` | pour une requête HTTP |
| `key_id` | `partner-a` | pour une requête authentifiée (jamais la clé) |

**Interdits** : clé d'API, mot de passe, URI de connexion, contenu d'une commande ou d'une prédiction, adresse e-mail ou toute donnée personnelle ([ADR-0006](ADR-0006-securite-acces-donnee.md), RGPD en séance 8). Le chemin est le **modèle de route**, pas l'URL réelle (pas d'identifiant de commande dans une étiquette).

### Niveaux

| Niveau | Usage | Environnement |
|---|---|---|
| `DEBUG` | Détail technique (ex. document rejeté à la lecture) | dev seulement |
| `INFO` | Événement métier ou de cycle de vie (démarrage, modèle chargé, requête terminée, réentraînement publié) | test, prod |
| `WARNING` | Situation anormale tolérée (documents rejetés, authentification désactivée, limite de débit atteinte) | tous |
| `ERROR` | Opération échouée, intervention possible | tous |

Le niveau se règle par `LOG_LEVEL` (défaut `INFO`) et le format par `LOG_FORMAT` (`json` en test et prod, `text` en dev pour rester lisible).

### Architecture

```mermaid
flowchart LR
    APP[API FastAPI<br/>JsonLogFormatter] -->|stdout JSON| RT[Runtime du conteneur]
    RET[scripts/retrain.py<br/>JsonLogFormatter] -->|stdout JSON| RT
    RT --> ALLOY[Grafana Alloy<br/>collecte + étiquettes]
    ALLOY -->|push| LOKI[(Loki<br/>étiquettes indexées,<br/>texte compressé)]
    LOKI --> GRAF[Grafana<br/>LogQL, tableaux de bord]
    GRAF -. trace_id .-> TEMPO[(Tempo, ADR-0015)]
    RT -. console, rétention courte .-> LA[(Log Analytics<br/>filet de sécurité)]
```

- **Étiquettes Loki** : seulement `service`, `env`, `level` (cardinalité faible). `trace_id`, `route` et `status` restent **dans la ligne**, jamais en étiquette : une étiquette à valeurs nombreuses (un `trace_id` par requête) fait exploser l'index.
- **Collecte** : Alloy lit la sortie des conteneurs ; en local, via le socket Docker monté en **lecture seule** (à ne jamais reproduire en production : le socket donne un accès étendu à l'hôte).
- **Log Analytics est conservé** comme filet de sécurité, avec une **rétention courte** : c'est la destination par défaut de la console d'Azure Container Apps ([ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md)), sans configuration ni coût de maintenance. L'analyse se fait dans Loki.

### Mise en œuvre (clean code)

1. **`JsonLogFormatter`** (`infrastructure/monitoring/json_logging.py`) : un `logging.Formatter` de la bibliothèque standard, **sans nouvelle dépendance**. Il ne fait que sérialiser un enregistrement en JSON (responsabilité unique) et lit `trace_id` / `span_id` du contexte de trace courant ([ADR-0015](ADR-0015-monitoring-traces-opentelemetry-tempo.md)).
2. **`configure_logging(settings)`** appelée par les composition roots (`main.py`, `scripts/retrain.py`, `scripts/train.py`) à la place de `logging.basicConfig` ; seul endroit qui connaît le format.
3. **Journal d'accès** : un seul événement `INFO` par requête, écrit par le middleware de l'[ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) (méthode, route, statut, durée, `key_id`). Il remplace tout log ad hoc par route.
4. **Audit** : les refus 401, 403 et 429 sont des événements `WARNING` avec le `key_id` concerné (qui a tenté quoi), ce qui répond à l'exigence d'audit de gouvernance du cours.
5. **Rétention Loki** : 30 jours (hypothèse ; la valeur réellement configurée dans `monitoring/loki-config.yml` est **14 jours**, voir [ADR-0019](ADR-0019-donnees-personnelles-architecture.md)). Au-delà, les journaux d'audit éventuellement exportés vers un stockage objet à froid.

### Budget de volume

Estimation volontairement prudente : 300 octets par ligne d'accès en JSON, 10 requêtes par seconde en moyenne :
300 × 10 = 3 000 octets/s ≈ **259 Mo par jour ≈ 7,8 Go sur 30 jours** ; au tarif du cours (0,024 $ par Go et par mois), environ **0,19 $ par mois** de stockage objet. Loin des 5 To du cours : ce volume est supportable en JSON complet. Ce chiffre est une hypothèse de charge, à remplacer par la mesure.

## Conséquences

- Chaque erreur 5xx est retrouvable par `trace_id` en un clic depuis la trace ou depuis l'alerte (parcours alerte → trace → logs du cours).
- Les messages de log existants restent valides ; ils gagnent leurs champs sans réécriture (le formateur enrichit l'enregistrement).
- Les journaux de l'API et du réentraînement partagent le même format : une requête LogQL suffit pour les deux.
- On renonce à l'outil du cours (ELK) et à la puissance de la recherche en texte intégral ; on garde la possibilité de standardiser plus tard des logs tiers (PostgreSQL, nginx) avec Alloy.
- Deux destinations pour les logs (Loki et Log Analytics) : doublon de coût, assumé tant que Loki n'est pas hébergé de façon durable.
- **Non vérifié :** le budget de volume et les rétentions sont des hypothèses ; la collecte Alloy → Loki n'a pas été essayée.

## État de la mise en œuvre (08/12/2026)

Implémenté et testé ; Loki et Alloy **non lancés** (pas de Docker).

- `JsonLogFormatter` + `configure_logging` (`infrastructure/monitoring/json_logging.py`) : JSON sur stdout, `trace_id`/`span_id` injectés depuis le tracer, uvicorn aligné (journal d'accès natif désactivé au profit de celui du middleware).
- Variables : `LOG_LEVEL`, `LOG_FORMAT` (`json` par défaut en `test` et `prod`, `text` en dev).
- Journal d'accès unique par requête (`express_delivery.access`) : `ERROR` ≥ 500, `WARNING` pour 401/403/429, sinon `INFO` ; la clé d'API n'est jamais journalisée, seulement son `key_id`.
- Collecte : `monitoring/alloy.alloy` (un seul label dynamique, `level`) et `monitoring/loki-config.yml` (14 jours de rétention).

## Critères de réexamen

- Besoin de recherche en texte intégral, d'agrégations lourdes ou d'analyse de sécurité avancée : passer à ELK (le format JSON est déjà prêt).
- Le volume dépasse les prévisions : réduire les journaux d'accès (échantillonnage des 2xx) ou la rétention.
- Hébergement durable de la pile : choisir entre conteneurs dans l'environnement Container Apps et service managé.
- L'équipe adopte le logging structuré d'OpenTelemetry (signal « logs » encore jeune) : remplacer `JsonLogFormatter` par son exportateur.

Related: [ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md) · [ADR-0005](ADR-0005-securite-entrees-sorties.md) · [ADR-0006](ADR-0006-securite-acces-donnee.md) · [ADR-0009](ADR-0009-conteneurisation-image-docker.md) · [ADR-0013](ADR-0013-orchestration-reentrainement.md) · [ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) · [ADR-0015](ADR-0015-monitoring-traces-opentelemetry-tempo.md) · [ADR-0017](ADR-0017-monitoring-performance-ml-derive.md) · [Architecture](../architecture.md) · [Journal](../journal/2026-12-08-seance-7-monitoring.md) · [Index](../../INDEX.md)
