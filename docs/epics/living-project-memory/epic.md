# Epic — Mémoire toujours à jour

## Statut

**CHOISI ET CONCEPTION VALIDÉE PAR LE PROPRIÉTAIRE LE 2026-12-28**, avec les décisions E1 à E3 comme proposé. La Story
S1 est acceptée depuis le 2026-12-28, S2 et S3 depuis le 2026-12-29. Aucune n'est encore installée. La conception de S4
est validée depuis le 2026-12-29. Ce document n'autorise ni activation, ni indexation, ni appel fournisseur. Chaque
Story garde ses propres accords.

- **Révision analysée :** `10efab97` (`origin/main`), par lecture du code et des documents. Aucun test lancé.
- **Préparation DevLog :** `DEVLOG_CONTEXT_ERROR`, aucun outil DevLog dans cette session. Tout vient du dépôt.

## Objectif

DevLog suit le dépôt, se rattrape après un échec, et dit clairement où il en est. Le propriétaire n'a plus besoin
d'une réparation manuelle pour que l'index corresponde au projet.

## Le problème

L'index des ADR de `devlog-ai` est resté `INCOMPLETE` du 11 au 28 décembre 2026. Il a fallu activer la surveillance
une fois, à la main ([constat](../../investigations/mise-a-jour-v114-ops-40.md#index-des-adr-de-devlog-ai)).

DevLog suit trois révisions par dépôt : **observée** (vue dans Git), **ingérée** (importée avec succès) et **de
référence** (celle de la dernière analyse). L'index suit la révision ingérée.

| # | Défaut | Preuve dans le code |
|---|---|---|
| P1 | Un import demandé par un utilisateur ou un agent enregistre les commits, sans faire avancer la révision ingérée. L'index n'est donc pas prévenu. | `ProjectHistoryServiceImpl` n'appelle pas `ProjectFreshnessService`. Seul `RepositorySyncJobExecutor` appelle `recordIngestedRevision`. |
| P2 | Relancer l'index des ADR à la main rend la tentative échouée de la même révision, sans la relancer. Pour les Stories, la relance fonctionne. | `AdrIndexingAdminService.schedule` passe `retryFailed=false` pour les ADR et `true` pour les Stories. |
| P3 | Une synchronisation qui échoue est recréée à chaque passage de la surveillance, toutes les 5 minutes par défaut, sans délai croissant ni limite. Après une réécriture de l'historique Git, elle échouerait sans fin. | `ScheduledRepositoryChangeDetector.scheduleSyncIfBehind` ne bloque que sur `PENDING` et `RUNNING`. `verifyAncestry` refuse une révision divergente. |
| P4 | Un index échoué n'est pas retenté tant que le dépôt ne change pas. | `CorpusIndexingRunService.continues` |
| P5 | La surveillance est désactivée sur l'installation conservée. Sans elle, rien n'avance. | [Mise à jour V114](../../investigations/mise-a-jour-v114-ops-40.md) |
| P6 | Un contexte peut être `FRESH` tout en signalant `PROJECT_CONTEXT_STALE`. | Limite L3 d'[Agent Response Reliability](../agent-response-reliability/epic.md#limites-acceptees) |

P3 et P4 sont lus dans le code. Ils n'ont pas été reproduits.

## Ce qui existe déjà et sera réutilisé

- la surveillance, qui lit la révision du dépôt sans le modifier ;
- les tâches de synchronisation durables, reprises après un arrêt ;
- l'événement `RepositoryRevisionIngestedEvent`, qui met l'index à jour ;
- la réutilisation des extraits inchangés, les plafonds, les quotas et la garde de contenu des embeddings ;
- les verrous qui empêchent deux imports de se gêner.

L'epic relie et complète ces éléments. Il n'ajoute ni service, ni file, ni dépendance.

## Stories

| # | Story | Résultat pour l'utilisateur | Effort |
|---|---|---|---|
| S1 | [0318 — Un import explicite met DevLog à jour](../../stories/0318-explicit-import-catch-up/story.md) | Un import suffit à rattraper le dépôt, et une relance relance vraiment (P1, P2) | S |
| S2 | [0319 — Échecs visibles et reprise bornée](../../stories/0319-visible-failures-bounded-retry/story.md) | Les échecs passagers se réparent seuls, avec un délai croissant et une limite. Les autres sont affichés avec leur cause et l'action à faire (P3, P4) | M |
| S3 | [0320 — Un seul état de fraîcheur](../../stories/0320-one-freshness-state/story.md) | L'agent et l'interface disent la même chose : révision du dépôt, révision importée, révision indexée (P6) | M |
| S4 | [0321 — Suivi automatique sur l'installation](../../stories/0321-automatic-follow-up-on-installation/story.md) | La surveillance reste activée, après une mise à jour et un essai (P5) | S, plus une opération |

S1 est utile seule. S2 doit précéder S4 : activer la surveillance en continu avec P3 multiplierait les échecs.
Les Stories S2 à S4 seront rédigées une par une, après acceptation de la précédente.

## Décisions validées le 2026-12-28

1. **E1 — Suivi automatique à terme.** *Accepté :* oui, avec S4 et un accord séparé au moment de l'activer.
2. **E2 — Envoi des ADR modifiés.** Quand l'indexation des ADR est activée, suivre le dépôt envoie leurs nouveaux
   extraits au fournisseur d'embeddings sans demander à chaque fois. *Accepté :* accepter pour les ADR seulement,
   avec les plafonds et la garde actuels. Les Stories restent exclues.
3. **E3 — ADR-062.** Il décrit ce cycle, mais son statut est encore `Proposed`, alors qu'une partie est en service. Il
   renvoie aussi les reprises à un futur ADR. *Accepté :* le compléter et vous le soumettre avec S2. S1 n'en dépend pas.

## Invariants

- Une lecture ne fait jamais avancer une révision suivie. Certaines lectures actualisent encore une copie de travail :
  dette connue, décrite dans l'ADR-062.
- La révision ingérée n'avance qu'après un import complet, et ne recule jamais.
- Suivre le dépôt ne lance aucune analyse par IA et ne crée aucune connaissance de confiance ([ADR-006](../../decisions/ADR-006.md)).
- Un seul service écrit l'état de fraîcheur (ADR-062, point 4).
- Un index utilisable reste en service pendant qu'un nouveau se construit.

## Hors périmètre

- La recherche sémantique de Stories : elle reste désactivée ([Story 0315](../../stories/0315-story-discovery-abstention/story.md)).
- Le registre DevLog, dont plusieurs Stories acceptées ne sont pas `COMPLETED` : tout changement demande un accord distinct.
- La réécriture de la mémoire après un historique Git réécrit : S2 l'explique, sans la réparer.
- Webhooks, nouvelles analyses automatiques, Product Value Validation et obligations de la Phase 10.
- L'exclusion possible d'Insights et de Decisions trouvés par la recherche par mots
  ([Hybrid RAG V2](../hybrid-rag-v2/epic.md#pourquoi-le-canal-project-wide-ne-fonctionne-pas)) : effet jamais mesuré, à
  traiter séparément s'il est confirmé.

## Critères de clôture (proposés)

1. Après une fusion dans `main`, sans action manuelle, les révisions observée, ingérée et indexée sont identiques en
   30 minutes au plus, hors suspension du quota. Vérifié sur trois changements d'ADR réels.
2. Un échec passager provoqué se répare seul. Un échec permanent s'arrête et affiche sa cause.
3. Aucune réponse ne présente comme à jour un contexte que DevLog sait en retard.
4. Aucun envoi au fournisseur hors du périmètre accepté en E2.

Ces critères mesurent l'actualité de la mémoire, pas la qualité des réponses.
