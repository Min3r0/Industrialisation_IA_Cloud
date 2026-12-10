---
title: ADR-0019 — Identification des données personnelles et prise en compte dans l'architecture
date: 2026-12-10
tags: [adr, architecture, rgpd, donnees-personnelles, gouvernance, securite, retention, seance-8]
aliases: [ADR-0019, RGPD, Données personnelles, Gouvernance des données, Cartographie des données]
status: Proposé
---

# ADR-0019 — Identification des données personnelles et prise en compte dans l'architecture

**Status :** Proposé (décisions techniques prêtes ; durées de conservation et rôles à faire valider par l'entreprise, voir « Non vérifié »)
**Date :** 10/12/2026
**Séance :** 8. Dans le tableau du cours #8 cet ADR porte le n° 0013 (« Identification des données personnelles + prise en compte dans l'architecture ») ; la numérotation du projet continue après l'[ADR-0018](ADR-0018-estimation-des-couts.md).
Ensemble : [ADR-0018 — estimation des coûts](ADR-0018-estimation-des-couts.md)

> [!warning] Ce document n'est pas un avis juridique
> Il applique le cours #8 au projet. La qualification juridique (donnée personnelle ou non, base légale, durées) revient au délégué à la protection des données (DPO) de l'entreprise.

## Contexte

Le cours #8 fixe le cadre : le **RGPD** (Union européenne, garanti en France par la CNIL), l'**AI Act** (produits contenant de l'IA), des certifications (HDS pour la santé, ISO 27001) et l'ANSSI pour la cybersécurité. Il distingue :

- le **responsable du traitement** (définit finalité et moyens), le **sous-traitant** (exécute dans le cadre convenu ; **l'équipe Data « construit, sécurise, trace, conserve »**) et le **DPO** (alerte, conseille, documente) ;
- une **donnée à caractère personnel** : toute donnée qui permet d'identifier une personne physique (nom, adresse postale, téléphone, numéro de sécurité sociale, adresse e-mail, plaque d'immatriculation, photo ou audio d'identité) ;
- quatre classes de données, qui **définissent l'infrastructure** : *personnelles* (hébergement sécurisé et certifié, anonymisation dès que possible, l'utilisateur voit ses données mais pas celles des autres), *santé* (UE, certification HDS), *confidentielles* (hébergement surveillé, authentification multifacteur, plus haut niveau de sécurité), *publiques* (aucune contrainte) ;
- la **contractualisation** : politique de conservation (pourquoi et combien de temps), adresse du DPO, SLA, redondance et localisation chez le fournisseur ;
- la **gouvernance** : segmentation par métier, par rôle (RBAC), par attribut (ABAC) ou par identifiant ; **principe du moindre privilège** ; **masquage** et **anonymisation** (retirer les colonnes personnelles *avant* traitement) ou pseudonymisation ;
- l'**anticipation des fins de support** (veille technologique, GitHub Dependabot pour les modules).

Le cours laisse **sans réponse écrite** la question « en cas de fuite de données, qui fait quoi ? » : la décision 8 ci-dessous la traite.

## Cartographie des données du projet

| Donnée | Où elle vit | Personnelle ? | Classe retenue |
|---|---|---|---|
| **12 variables de commande** : `hour`, `day_of_week`, `weekend`, `distance_km`, `order_value_eur`, `weight_kg`, `stock_available`, `preparation_time_min`, `carrier_capacity`, `weather`, `delivery_zone`, `customer_type` ([domain/features.py](../../src/express_delivery/domain/features.py)) | MongoDB analytique de l'ERP ([ADR-0011](ADR-0011-source-donnees-postgresql-mongodb.md)), stockage des commandes de l'API ([ADR-0001](ADR-0001-stockage-commandes-clients.md)), tableaux d'entraînement | **Seules, non** : aucun nom, adresse, téléphone ni e-mail. `customer_type` dit seulement si le client est un particulier ou une entreprise | Confidentielle (commerciale), faible |
| **`order_id`** (`ERP-00011001`, `CMD-000001`) + **`order_date`** | Mêmes lieux ; `OrderRecord` ; **jamais** dans les variables du modèle | **Oui, indirectement** : l'ERP relie l'identifiant à un client. Accolé aux 12 variables (valeur, distance, zone, jour et heure), il rend une commande **ré-identifiable** par qui accède à l'ERP | **Personnelle (pseudonyme)** |
| **Adresse IP des appelants** | Journalisation de l'API Management ([ADR-0005](ADR-0005-securite-entrees-sorties.md) : liste blanche d'IP, « journalisation de chaque appel ») ; journaux d'*ingress* de Container Apps et Log Analytics ; en dev sans authentification, la clé du limiteur de débit est `ip:<hôte>`, en mémoire seulement ([api/security.py](../../src/express_delivery/api/security.py)) | **Oui** (le RGPD la considère comme une donnée personnelle) ; les appelants sont des **applications de partenaires**, ce qui limite le risque mais ne l'annule pas | Personnelle |
| **`key_id`** (identifiant d'une clé d'API) | Journaux d'accès ([ADR-0016](ADR-0016-monitoring-logs-json-loki.md)), `API_KEYS` | Non : désigne une application cliente. **Sauf** si l'on nomme une clé du nom d'une personne | Confidentielle |
| Empreintes SHA-256 des clés, chaîne de connexion MongoDB | Key Vault, `API_KEYS` ([ADR-0006](ADR-0006-securite-acces-donnee.md)) | Non | Confidentielle (secret) |
| Modèle, profil de référence de la dérive, runs MLflow, métriques | `artifacts/models`, `mlruns/`, Prometheus ([ADR-0007](ADR-0007-suivi-experiences-mlflow.md), [0017](ADR-0017-monitoring-performance-ml-derive.md)) | Non : agrégats et paramètres ; aucune ligne de commande | Confidentielle (propriété intellectuelle) |
| Journaux, traces, métriques | Loki, Tempo, Prometheus ([ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) à [0016](ADR-0016-monitoring-logs-json-loki.md)) | Non, **par construction** : route en modèle, `key_id`, pas de contenu de commande | Interne |
| Comptes humains (équipe) | Entra ID, GitHub | Oui, mais hors du périmètre des données clients | — |

**Conclusions.**

- Il n'y a **aucune donnée de santé** : la certification **HDS n'est pas requise**.
- Il n'y a **aucune donnée directement identifiante** dans ce que l'application manipule. Le risque est **indirect** : l'identifiant de commande, ré-identifiable dans l'ERP.
- Par précaution, on **traite tout le flux de commandes comme personnel** tant que le DPO n'a pas tranché : c'est le choix qui coûte le moins si l'on se trompe.
- L'ERP **réel** peut contenir davantage de champs que le simulateur (noms, adresses de livraison, coordonnées). Le projet n'en reçoit **aucun** : la lecture de MongoDB utilise une **projection** limitée à `order_id`, `order_date` et aux 12 variables ([order_document_mapper.py](../../src/express_delivery/infrastructure/mongo/order_document_mapper.py)), et `POST /v1/orders` refuse tout champ en trop (`extra="forbid"`, HTTP 422, [api/schemas.py](../../src/express_delivery/api/schemas.py)).

## Options considérées

| Option | Avantage | Inconvénient |
|---|---|---|
| A. **Ne rien changer** (les 12 variables ne sont pas personnelles) | Aucun travail | Ignore le pseudonyme `order_id`, l'adresse IP et deux lacunes d'accès (ci-dessous) ; indéfendable à l'oral |
| B. **Minimiser par construction, cloisonner, borner la conservation** (retenue) | Aucune donnée directe à protéger ; changements locaux et testables ; cohérent avec les ADR existants | Demande une décision de l'entreprise sur les durées et une purge à écrire |
| C. **Anonymiser ou pseudonymiser toutes les données dès l'entrée** (hachage de `order_id`) | Réduit la ré-identification | L'`order_id` sert déjà au dédoublonnage et au `GET /v1/orders/{id}` : le hacher casse le contrat OpenAPI ; gain faible tant que l'ERP reste la seule table de correspondance |
| D. **Chiffrement des champs au repos par l'application** | Protège contre la lecture du disque | Surdimensionné : le chiffrement au repos est déjà fourni par les services Azure ([ADR-0006](ADR-0006-securite-acces-donnee.md)) |

## Décision

**Option B**, en dix points.

1. **Classification.** Le flux de commandes (`order_id`, `order_date`, 12 variables) est classé **personnel, risque faible**. L'adresse IP est classée **personnelle**. Tout le reste est **confidentiel** ou **interne**. Le tableau ci-dessus est la référence et se met à jour à chaque nouveau champ.
2. **Rôles.** L'**entreprise** est le *responsable du traitement* ; **l'équipe Data du projet** est *sous-traitant*, et **construit, sécurise, trace et conserve**. Le **DPO** reçoit le tableau de cartographie. L'**adresse du DPO** figure dans le README et `SECURITY.md` (la valeur est **à fournir par l'entreprise**, on ne l'invente pas).
3. **Minimisation à l'entrée.** On conserve les deux garde-fous existants (projection MongoDB, `extra="forbid"`) et on **ajoute un test** qui échoue si un champ est ajouté à `ORDER_PROJECTION` ou au schéma de commande sans être déclaré dans la cartographie. Aucune donnée personnelle directe n'est demandée ni lue.
4. **Ce qui ne sort jamais du périmètre d'ingestion.** `order_id` et `order_date` ne sont **jamais** : une variable du modèle (`FEATURE_COLUMNS`), un paramètre ou un artefact MLflow, une étiquette ou une valeur de métrique, un attribut de trace, un champ de journal ou une étiquette Loki. Les ADR [0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) à [0017](ADR-0017-monitoring-performance-ml-derive.md) le respectent déjà ; cette règle devient un **critère de revue de toute nouvelle instrumentation**.
5. **Adresses IP.** L'application n'en journalise **aucune** (champs de l'[ADR-0016](ADR-0016-monitoring-logs-json-loki.md)). Dans **API Management** et **Container Apps** : l'IP sert au filtrage et reste dans le journal de la plateforme avec une **rétention courte (30 jours)** ; les journaux de la plateforme ne sont **pas** envoyés vers Loki ni vers la pile de monitoring déportée ([ADR-0018](ADR-0018-estimation-des-couts.md)). À vérifier au moment de la configuration.
6. **Hébergement.** Azure **France Central** (Union européenne) pour les données de commandes de l'API et pour tout ce qui contient un `order_id`. L'hébergeur est certifié **ISO 27001** : le certificat est à joindre au dossier de soutenance (à télécharger sur le portail de conformité de l'hébergeur, non fait ici). **Pas de HDS.** La pile de monitoring (VPS OVH, [ADR-0018](ADR-0018-estimation-des-couts.md)) ne reçoit **aucune** donnée personnelle (point 4). Pour la production, on exige l'équivalent d'un data center **Tier 3** (99,982 % de disponibilité, environ 1,6 h d'interruption par an, cours #8) : à confirmer dans le SLA de l'hébergeur, que l'on n'a pas lu.
7. **Accès : moindre privilège.**
   - **Combler la lacune de l'[ADR-0006](ADR-0006-securite-acces-donnee.md)** : un `user` peut aujourd'hui relire n'importe quelle commande. On enregistre le **`key_id` propriétaire** à la création et `GET /v1/orders/{order_id}` ne renvoie que les commandes de **son** client ; pour les autres, **404** (pas 403, afin de ne pas révéler qu'un identifiant existe). C'est du contrôle **par attribut** (propriétaire = appelant), sans nouvelle route : le contrat OpenAPI ne change pas. *À implémenter.*
   - Le rôle **`admin`** n'est jamais utilisé pour l'exploitation courante : on ne confie pas « tout » à un seul compte, comme le cours le dit du PDG. Les accès humains à Key Vault, à la base et au registre passent par Entra ID et RBAC Azure au plus juste ([ADR-0006](ADR-0006-securite-acces-donnee.md)).
   - **MongoDB de l'ERP** : authentification **obligatoire** en test et production, **utilisateur en lecture seule** (rôle `read`), `MONGO_URI` dans Key Vault. Condition posée par l'[ADR-0011](ADR-0011-source-donnees-postgresql-mongodb.md), **toujours ouverte** : une base sans authentification n'est pas compatible avec des données personnelles.
   - Aucune donnée personnelle n'est affichée dans Grafana : les tableaux de bord ne montrent que des agrégats.
8. **Fuite de données : qui fait quoi.**

   | Étape | Qui | Comment |
   |---|---|---|
   | Détecter | Équipe Data | Alertes de l'[ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) (pics de 401, 403, 429) et événements d'audit de l'[ADR-0016](ADR-0016-monitoring-logs-json-loki.md) (`key_id`) |
   | Contenir | Équipe Data | Retirer l'entrée de la clé concernée dans `API_KEYS` et la remplacer (rotation, [ADR-0006](ADR-0006-securite-acces-donnee.md)) ; couper l'accès MongoDB ; désactiver la révision fautive (Blue / Green, [ADR-0004](ADR-0004-strategie-deploiement-blue-green.md)) |
   | Alerter | Équipe Data → DPO | Immédiatement, avec : quelles données, quel `key_id`, quelle fenêtre de temps |
   | Notifier | Responsable du traitement (l'entreprise), avec le DPO | Notification à la **CNIL** dans les **72 heures** après la prise de connaissance, si la violation présente un risque pour les personnes (délai du RGPD, à valider avec le DPO) |
   | Documenter | Équipe Data + DPO | Registre des violations, cause, correctifs |

9. **Conservation (hypothèses à valider avec le DPO).**

   | Donnée | Durée | Mise en œuvre |
   |---|---|---|
   | Commandes collectées par l'API | **12 mois**, puis suppression de la ligne | Tâche de purge à écrire (`scripts/purge_orders.py`, planifiée comme le réentraînement, [ADR-0013](ADR-0013-orchestration-reentrainement.md)) |
   | Journaux Loki | 14 jours (valeur configurée dans `monitoring/loki-config.yml`) | Déjà en place ; l'[ADR-0016](ADR-0016-monitoring-logs-json-loki.md) parle de 30 jours en hypothèse : l'écart est à corriger dans ce document |
   | Traces Tempo | 7 jours | [ADR-0015](ADR-0015-monitoring-traces-opentelemetry-tempo.md) |
   | Journaux de plateforme (API Management, Container Apps) | 30 jours | À configurer |
   | Modèles, runs MLflow, profils de dérive | Conservés | Aucune donnée personnelle ; versions immuables ([ADR-0002](ADR-0002-stockage-artefacts-modele.md)) |

   **Droit à l'effacement** : une demande d'effacement d'une commande se traite en supprimant la commande du stockage de l'API par son identifiant ; la commande disparaît des réentraînements suivants. Un modèle **déjà publié** n'est pas réentraîné à chaque demande : il ne contient ni identifiant ni ligne de commande, et cette limite est **assumée et documentée** (à faire valider par le DPO).
10. **Fins de support et dépendances.** `.github/dependabot.yml` est déjà présent ; on s'assure qu'il couvre **pip, Docker et GitHub Actions**. La base **PostgreSQL de l'ERP n'est plus mise à jour depuis 2023** ([ADR-0011](ADR-0011-source-donnees-postgresql-mongodb.md)) : c'est un **risque de sécurité** à remonter à l'entreprise, hors de notre périmètre mais **à écrire dans le dossier**. Les versions de Python, de scikit-learn et de l'image de base sont revues à chaque version mineure.

### Autres cadres du cours

- **AI Act** : le modèle prédit l'éligibilité d'une commande à la livraison express. À notre connaissance, il **ne relève pas** des usages à haut risque (emploi, crédit, éducation, services essentiels…), donc **risque minimal** ; à confirmer par le DPO. Obligation pratique retenue : documenter ce que fait le modèle et ses limites (étiquette par règle métier, [ADR-0012](ADR-0012-cible-express-regle-metier-erp.md) ; absence de vérité terrain, [ADR-0017](ADR-0017-monitoring-performance-ml-derive.md)).
- **Décision automatisée** : refuser l'express à une commande n'a pas d'effet juridique sur une personne. Point d'attention : `customer_type` (particulier ou entreprise) est une **variable du modèle** alors que **la règle d'étiquetage ne s'en sert pas** (stock, préparation, heure, poids, météo, distance, zone). Le modèle peut donc en tirer un effet que la règle n'a pas voulu : à vérifier dans l'évaluation par groupe.
- **Contractualisation** : au contrat de l'hébergeur, exiger **localisation dans l'UE, redondance et SLA** ; côté partenaires, **la politique de conservation** (pourquoi on garde, combien de temps) accompagne la documentation de l'API.

## Conséquences

- Le projet peut **dire quelles données il manipule, lesquelles sont personnelles et pourquoi** : c'est le livrable demandé (« documentation obligatoire »).
- Trois changements de code sont identifiés, aucun ne modifie le contrat OpenAPI : le **propriétaire de la commande** (`key_id`) et son filtre, la **purge** à 12 mois, le **test de cartographie**. Ils respectent les ports existants (`OrderStore`, `ApiKeyStore`) : ajout d'une méthode et de colonnes, pas de refonte (O de SOLID).
- Un identifiant propriétaire dans la table des commandes est **lui-même une donnée à protéger** : le stockage est celui du PostgreSQL privé de l'[ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md) (endpoints privés, [ADR-0005](ADR-0005-securite-entrees-sorties.md)).
- La conservation limitée à 12 mois **réduit le jeu de données de réentraînement** de l'API, mais pas celui de l'ERP (MongoDB), qui reste la source de l'entraînement ([ADR-0011](ADR-0011-source-donnees-postgresql-mongodb.md)).
- Les conditions d'ouverture de l'ADR-0011 (authentification MongoDB) deviennent **bloquantes pour la mise en production**.

## Non vérifié

- **Aucun avis du DPO** : la qualification de l'`order_id` en pseudonyme, la liste des durées et la limite sur les modèles déjà publiés sont **mon analyse**, pas une décision juridique.
- **Rien n'a été implémenté** dans cette séance : propriétaire de commande, purge et test de cartographie sont **à faire**.
- Ce qui se trouve **réellement** dans l'ERP de l'entreprise n'est pas connu : on n'a vu que le simulateur (`tp4-bdd.zip`).
- La conservation des IP dans API Management et Container Apps **n'a pas été examinée** dans une vraie configuration (rien n'est déployé).
- Le délai de 72 heures vers la CNIL, les certificats ISO 27001 et le SLA de l'hébergeur sont cités du cours ou de la connaissance générale, **pas relus dans leurs textes**.
- Le Tier 3 exigé du data center est un critère du cours, pas une propriété vérifiée de la région Azure choisie.

## Critères de réexamen

- Un champ à caractère personnel direct (nom, adresse, e-mail, téléphone) devient nécessaire au modèle : repasser par une analyse d'impact et réexaminer l'option C (anonymisation).
- Le DPO qualifie l'`order_id` autrement, ou impose d'autres durées.
- Des données de santé ou des données confidentielles au sens du cours entrent dans le périmètre : exigences HDS ou hébergement renforcé.
- Un client demande l'effacement dans les modèles : réentraînement à la demande ou modèle par client.
- L'API est ouverte à des utilisateurs finaux (et non plus à des applications) : les adresses IP, les journaux d'accès et le cloisonnement deviennent beaucoup plus sensibles.

Related: [ADR-0001](ADR-0001-stockage-commandes-clients.md) · [ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md) · [ADR-0004](ADR-0004-strategie-deploiement-blue-green.md) · [ADR-0005](ADR-0005-securite-entrees-sorties.md) · [ADR-0006](ADR-0006-securite-acces-donnee.md) · [ADR-0011](ADR-0011-source-donnees-postgresql-mongodb.md) · [ADR-0012](ADR-0012-cible-express-regle-metier-erp.md) · [ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) · [ADR-0016](ADR-0016-monitoring-logs-json-loki.md) · [ADR-0017](ADR-0017-monitoring-performance-ml-derive.md) · [ADR-0018](ADR-0018-estimation-des-couts.md) · [Architecture](../architecture.md) · [Journal](../journal/2026-12-10-seance-8-couts-donnees-personnelles.md) · [Index](../../INDEX.md)
