---
title: ADR-0018 — Estimation des coûts de la mise en production
date: 2026-12-10
tags: [adr, architecture, couts, finops, azure, ovh, monitoring, seance-8]
aliases: [ADR-0018, Estimation des coûts, Coûts, FinOps, Budget cloud]
status: Proposé
---

# ADR-0018 — Estimation des coûts de la mise en production

**Status :** Proposé (chiffres calculés, hypothèses à valider ; voir « Non vérifié »)
**Date :** 10/12/2026
**Séance :** 8. Dans le tableau du cours #8 cet ADR porte le n° 0012 (« Estimation des coûts ») ; la numérotation du projet continue après l'[ADR-0017](ADR-0017-monitoring-performance-ml-derive.md).
Ensemble : [ADR-0019 — données personnelles](ADR-0019-donnees-personnelles-architecture.md)

## Contexte

Le cours #8 liste les sources de dépenses d'un projet d'IA, **hors compétences humaines** : entraînement (serveurs, CPU, GPU, RAM), stockage (données, logs), exposition (hébergement, bande passante), infrastructure (monitoring, serveurs), certification (ISO 27001), annotation des données (labellisation) et sécurité (pentesting). Il oppose deux formules, **on-premise** (bâtiment, énergie et réseau redondants, matériel, refroidissement, personnel, accès sécurisé ; coût lié au *tier* du data center) et **cloud** (facturation à l'usage ou capacité réservée), avec les grilles tarifaires OVH Cloud en exemple.

Ce que le projet a décidé jusqu'ici, et qui fait les coûts :

| Source du cours | Ce que le projet utilise | Décision d'origine |
|---|---|---|
| Exposition | Azure Container Apps (une révision active par version, Blue / Green), Azure API Management devant | [ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md), [0004](ADR-0004-strategie-deploiement-blue-green.md), [0005](ADR-0005-securite-entrees-sorties.md) |
| Stockage | PostgreSQL Flexible Server (commandes de l'API), Azure Files (modèles), Container Registry (images), Key Vault (secrets) | [ADR-0001](ADR-0001-stockage-commandes-clients.md), [0002](ADR-0002-stockage-artefacts-modele.md), [0003](ADR-0003-hebergement-plateforme-deploiement.md) |
| Entraînement | scikit-learn sur CPU, réentraînement planifié, jamais de GPU | [ADR-0007](ADR-0007-suivi-experiences-mlflow.md), [0013](ADR-0013-orchestration-reentrainement.md) |
| Infrastructure | Pile de monitoring à cinq conteneurs : Prometheus, Grafana, Loki, Tempo, Alloy ; hébergement durable **resté ouvert** | [ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) à [0017](ADR-0017-monitoring-performance-ml-derive.md) |
| Annotation | **0 €** : l'étiquette est une règle métier, pas une labellisation humaine | [ADR-0012](ADR-0012-cible-express-regle-metier-erp.md) |
| Certification | Aucune propre au projet ; hébergeur certifié (voir [ADR-0019](ADR-0019-donnees-personnelles-architecture.md)) | — |
| Sécurité | Contrôles intégrés (clés, rôles, réseau privé) ; **aucun test d'intrusion budgété** | [ADR-0005](ADR-0005-securite-entrees-sorties.md), [0006](ADR-0006-securite-acces-donnee.md) |

Les bases de l'ERP (PostgreSQL de production, MongoDB analytique, [ADR-0011](ADR-0011-source-donnees-postgresql-mongodb.md)) existent déjà : leur coût est porté par l'ERP, **hors périmètre** de cette estimation.

Besoin : savoir **ce que coûte la production par mois**, **ce qui domine la facture**, et **à partir de quel volume la décision doit être revue**, avant la soutenance du 15/01.

## Méthode

- Tarifs **publics, avant remises, sans taxes**. Les montants Azure sont en **dollars** (sources en anglais, région de référence indiquée) ; les montants OVH sont en **euros HT**, tels que sur les diapositives du cours #8. **On ne convertit pas** : mélanger les devises ajouterait une erreur sans changer les ordres de grandeur.
- Charge de référence : **10 requêtes par seconde en moyenne**, soit 10 × 86 400 × 30 = **25,92 millions de requêtes par mois**. C'est la même hypothèse que le budget de logs de l'[ADR-0016](ADR-0016-monitoring-logs-json-loki.md) ; elle est **volontairement prudente** pour un service appelé par des partenaires.
- Une prédiction prend environ 12 ms ([ADR-0017](ADR-0017-monitoring-performance-ml-derive.md)) : à 10 requêtes par seconde, une réplique de 0,5 vCPU et 1 GiB (une combinaison autorisée par Container Apps) suffit. Elle reçoit du trafic en continu : on la compte **toujours active** (jamais au tarif réduit d'inactivité), ce qui donne le haut de la fourchette.

## Tarifs relevés

| Poste | Tarif | Source |
|---|---|---|
| Container Apps, vCPU active | 0,000024 $ par vCPU-seconde (inactif : 0,000003 $) ; gratuits chaque mois et par abonnement : 180 000 vCPU-s, 360 000 GiB-s, 2 millions de requêtes | [Microsoft Tech Community](https://techcommunity.microsoft.com/blog/appsonazureblog/understanding-idle-usage-in-azure-container-apps/4419197) (région Central US), [Microsoft Learn](https://learn.microsoft.com/en-us/azure/container-apps/billing) |
| Container Apps, mémoire | 0,000003 $ par GiB-seconde | [DevZero](https://www.devzero.io/blog/azure-container-apps-pricing) (East US) ; Microsoft écrit « par Mo » : coquille probable, on retient le GiB |
| Container Apps, requêtes | 0,40 $ par million au-delà des 2 millions gratuits (0,3646 € par million en France Central selon l'API tarifaire Azure) | [DevZero](https://www.devzero.io/blog/azure-container-apps-pricing) ; API tarifaire Azure |
| API Management, niveau Consommation | 1 million d'appels gratuits par mois, puis environ 3,50 $ par million | [Microsoft Learn](https://learn.microsoft.com/en-us/training/modules/introduction-to-azure-api-management/2-what-is-azure-api-management) pour la gratuité ; [ERPResearch](https://erpresearch.com/erp-add-ons/api-management/azure-api-management/pricing) pour le prix (source tierce) |
| API Management, niveau Développeur | environ 50 $ par mois, **sans SLA, non destiné à la production** | [ERPResearch](https://erpresearch.com/erp-add-ons/api-management/azure-api-management/pricing), [Microsoft Learn](https://learn.microsoft.com/lv-lv/azure/api-management/plan-manage-costs) |
| PostgreSQL Flexible Server B1ms (1 vCPU, 2 GiB) | à partir de 12 $ par mois, **calcul seul** (stockage, sauvegardes, trafic en plus), États-Unis Est | [Bytebase](https://www.bytebase.com/dbcost/azure-flexible/instance/B1ms/) |
| Container Registry, niveau Basique | 0,167 $ par jour, 10 Go inclus | [Microsoft Learn](https://learn.microsoft.com/lt-lt/azure/container-registry/container-registry-skus) |
| OVH, VPS-1 / 2 / 3 / 4 | 3,81 / 7,21 / 10,40 / 19,96 € HT par mois ; VPS-2 : 4 vCores, 8 Go de RAM, 75 Go NVMe, sauvegarde quotidienne | cours #8, diapositive « VPS » |
| OVH, AI Deploy `ai1-1-cpu` | 0,03 € par heure, environ 24,09 € par mois (1 vCore, 4 Go) | cours #8, diapositive « AI Deploy » |
| OVH, PostgreSQL de production B3-8 | 325,58 € HT par mois (2 nœuds, 8 Go, 2 vCores) | cours #8, diapositive « PostgreSQL » |
| OVH, serveur dédié Advance | à partir de 114,99 € HT par mois | cours #8, diapositive « Serveurs dédiés » |

Non relevés, faute de prix lisible (les pages Microsoft affichent « $- ») : Key Vault, Azure Files, trafic sortant, Log Analytics, stockage de PostgreSQL. Ils ne sont **pas** inclus dans les totaux.

## Options considérées

| Option | Avantage | Inconvénient |
|---|---|---|
| A. **Azure serverless** (état actuel, ADR-0003) | Blue / Green, TLS, sondes, secrets « sur étagère » ; paiement à l'usage ; production prête sans administrer de serveur | Dépendance à Azure ; API Management devient le premier poste de la facture quand le trafic monte (voir calculs) |
| B. **OVH managé** (AI Deploy + PostgreSQL de production) | Fournisseur européen, facturation à l'heure | PostgreSQL managé de production à 325,58 € HT par mois, soit **environ 25 fois** le B1ms d'Azure (mais deux nœuds contre un, et sans comparer les devises) ; pas de Blue / Green natif |
| C. **VPS OVH** (Docker Compose sur VPS-3, 10,40 € HT par mois) | Coût plancher, pile de monitoring incluse, maîtrise complète | Mises à jour, sauvegardes, TLS, répartition de charge et astreinte à notre charge ; aucun SLA sur la diapositive ; Blue / Green à construire |
| D. **On-premise** | Données dans nos murs | Bâtiment, double alimentation, double réseau, refroidissement, personnel, accès sécurisé : un ordre de grandeur au-dessus pour un seul service ; contraire à la contrainte « pas d'administration de serveurs » ([ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md)) |

## Décision

1. **On conserve Azure** (option A) pour test et production. Les chiffres ne remettent pas l'[ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md) en cause : les options B et D coûtent davantage pour moins de services livrés, et l'option C déplace le coût vers du temps de travail humain, que le cours exclut de l'estimation mais que l'équipe réduite ne peut pas absorber.
2. **Budget mensuel de référence** (charge de 10 requêtes par seconde, calcul ci-dessous) : environ **147 $ en production** et **21 $ en test**, hors postes non relevés.
3. **L'API Management est le poste à surveiller.** Au niveau Consommation, il passe de 6 $ (1 requête par seconde) à 87 $ (10) puis 450 $ (50 par seconde). On garde ce niveau jusqu'à environ **10 millions d'appels par mois**, puis on compare avec un niveau à capacité fixe (voir critères de réexamen).
4. **Pile de monitoring : un VPS OVH VPS-2 (7,21 € HT par mois) pour test et production** (hypothèse à confirmer, voir « Non vérifié »), au lieu de cinq conteneurs Container Apps ou d'un service managé. Les signaux ne contiennent aucune donnée personnelle ([ADR-0016](ADR-0016-monitoring-logs-json-loki.md), [ADR-0019](ADR-0019-donnees-personnelles-architecture.md)), ce qui rend ce déport acceptable. Il ne change pas le code : tout passe par OTLP et `/metrics` ([ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md), [0015](ADR-0015-monitoring-traces-opentelemetry-tempo.md)).
5. **Règles de maîtrise** appliquées dès la première mise en production :
   - un **budget Azure** par groupe de ressources (`dev`, `test`, `prod`) avec alertes à 50 %, 80 % et 100 % ;
   - des **étiquettes** `env` et `projet` sur chaque ressource, pour attribuer la dépense ;
   - `test` descend **à zéro réplique** hors heures de travail ; le serveur PostgreSQL de test est **arrêté** hors heures de travail ;
   - rétentions courtes : Loki 14 jours (valeur réellement configurée dans `monitoring/loki-config.yml`), Tempo 7 jours, échantillonnage des traces à 10 % ([ADR-0015](ADR-0015-monitoring-traces-opentelemetry-tempo.md)) ;
   - pas de niveau `DEBUG` en production ([ADR-0016](ADR-0016-monitoring-logs-json-loki.md)) ;
   - revue mensuelle de la facture face à ce tableau.

### Calcul de la production (10 requêtes par seconde, mois de 30 jours)

| Poste | Calcul | Montant |
|---|---|---|
| Container Apps, vCPU | (0,5 × 2 592 000 − 180 000) × 0,000024 | 26,78 $ |
| Container Apps, mémoire | (1 × 2 592 000 − 360 000) × 0,000003 | 6,70 $ |
| Container Apps, requêtes | (25,92 − 2) M × 0,40 | 9,57 $ |
| API Management, Consommation | (25,92 − 1) M × 3,50 | 87,22 $ |
| PostgreSQL Flexible Server B1ms | tarif de calcul, stockage exclu | 12,00 $ |
| Container Registry, Basique | 0,167 × 30 | 5,01 $ |
| **Total production relevé** | | **≈ 147,28 $** |

Test : une réplique 0,5 vCPU / 1 GiB active 8 h par jour, 22 jours par mois (633 600 s), au tarif plein parce que les gratuités mensuelles sont déjà consommées par la production (elles sont **par abonnement**) : 0,5 × 633 600 × 0,000024 + 633 600 × 0,000003 = 7,60 + 1,90 = **9,50 $**, plus PostgreSQL 12 $ s'il reste allumé : **≈ 21,50 $**. Hypothèse : le test n'a pas d'API Management.

Monitoring : **7,21 € HT par mois** (VPS-2, cours #8).

### Sensibilité au volume

| Requêtes par seconde | Requêtes par mois | Container Apps (calcul + requêtes) | API Management (Consommation) | Total relevé, production |
|---|---|---|---|---|
| 1 | 2,59 M | 33,48 + 0,24 = 33,72 $ | 5,57 $ | ≈ 56 $ |
| 10 | 25,92 M | 33,48 + 9,57 = 43,05 $ | 87,22 $ | ≈ 147 $ |
| 50 | 129,6 M | 72,36 + 51,04 = 123,40 $ (2 répliques de 0,5 vCPU / 1 GiB) | 450,10 $ | ≈ 591 $ |

Le total ajoute PostgreSQL (12 $) et le registre (5,01 $). À 50 requêtes par seconde, API Management représente 76 % de la facture relevée.

### Autres sources de dépenses du cours

| Source | Estimation | Commentaire |
|---|---|---|
| Entraînement | Négligeable | CPU seul, une exécution par jour ([ADR-0013](ADR-0013-orchestration-reentrainement.md)) ; en supposant 10 minutes d'une réplique de 1 vCPU, 30 × 600 s = 18 000 vCPU-s, soit **environ 10 % de la gratuité mensuelle** de 180 000. La durée réelle n'est pas mesurée. |
| Stockage des logs | ≈ 7,8 Go sur 30 jours | Budget de l'[ADR-0016](ADR-0016-monitoring-logs-json-loki.md), tenu sur le disque du VPS-2 (75 Go) |
| Annotation | 0 € | Étiquette fournie par une règle ; si l'étiquette devenait « livraison réellement express », il faudrait la collecter (ou la labelliser) : c'est un coût futur ([ADR-0012](ADR-0012-cible-express-regle-metier-erp.md)) |
| Certification | 0 € propre | ISO 27001 de l'hébergeur ; pas de certification propre visée |
| Sécurité | **non budgété** | Test d'intrusion : à planifier avant une vraie mise en production |
| Jetons LLM | 0 € | Aucun LLM dans le projet |

## Conséquences

- Une **ligne de dépense dominante est identifiée** (API Management) et chiffrée : la soutenance peut défendre le choix **et** son critère de sortie.
- Le coût réel dépend du trafic, pas du code : aucune modification du dépôt n'est nécessaire.
- Le déport de la pile de monitoring sur un VPS ajoute un **second fournisseur** et un composant à maintenir ; les flux sortants de l'API vers ce VPS doivent passer par TLS avec authentification (à décrire dans la configuration d'Alloy).
- La prudence sur le trafic (10 requêtes par seconde) est un **choix de scénario**, pas une mesure : tant que l'API n'a pas de trafic réel, le budget est une borne haute plausible.

## Non vérifié

- **Aucun prix n'a été relevé dans le calculateur Azure** : les pages tarifaires renvoient « $- » sans exécution du site. Les tarifs viennent de pages Microsoft (Container Apps, vCPU et gratuités), d'un article de DevZero (mémoire, requêtes) et de **sources tierces** (API Management, PostgreSQL). Ils sont en dollars, pour des régions américaines pour la plupart ; **la région France Central est en général plus chère**. Refaire le calcul dans le calculateur Azure, région France Central, avant de s'engager.
- L'hypothèse de 10 requêtes par seconde, l'allocation 0,5 vCPU / 1 GiB, le fait de **ne jamais utiliser le tarif d'inactivité** et l'absence d'API Management en test sont des hypothèses.
- Le niveau d'API Management prévu par l'[ADR-0005](ADR-0005-securite-entrees-sorties.md) n'y est pas précisé : on a supposé **Consommation**. Un niveau à capacité fixe changerait la structure du coût (forfait au lieu de paiement à l'appel).
- La pile de monitoring n'a **jamais été lancée** (pas de Docker, [journal de la séance 7](../journal/2026-12-08-seance-7-monitoring.md)) : sa consommation mémoire sur un VPS-2 de 8 Go est une estimation, pas une mesure.
- Le trafic sortant, Key Vault, Azure Files, Log Analytics et le stockage de PostgreSQL ne sont pas comptés.

## Critères de réexamen

- Le volume dépasse **10 millions d'appels par mois** : comparer le niveau Consommation d'API Management à un niveau à capacité fixe ; en dessous, la gratuité d'un million d'appels suffit presque à zéro.
- La facture réelle dépasse de **plus de 30 %** le budget de référence deux mois de suite.
- La pile de monitoring a besoin de plus de 8 Go de mémoire ou de 75 Go de disque : passer au VPS-3 (10,40 € HT) ou à un service managé.
- Un client impose l'hébergement chez un fournisseur européen unique : réexaminer l'option B avec le prix réel d'un PostgreSQL de taille adaptée.
- Le trafic devient faible et régulier : la **réservation de capacité** (savings plan, un ou trois ans) devient intéressante pour la réplique toujours active.

Related: [ADR-0003](ADR-0003-hebergement-plateforme-deploiement.md) · [ADR-0004](ADR-0004-strategie-deploiement-blue-green.md) · [ADR-0005](ADR-0005-securite-entrees-sorties.md) · [ADR-0013](ADR-0013-orchestration-reentrainement.md) · [ADR-0014](ADR-0014-monitoring-metriques-prometheus-grafana.md) · [ADR-0015](ADR-0015-monitoring-traces-opentelemetry-tempo.md) · [ADR-0016](ADR-0016-monitoring-logs-json-loki.md) · [ADR-0019](ADR-0019-donnees-personnelles-architecture.md) · [Architecture](../architecture.md) · [Journal](../journal/2026-12-10-seance-8-couts-donnees-personnelles.md) · [Index](../../INDEX.md)
