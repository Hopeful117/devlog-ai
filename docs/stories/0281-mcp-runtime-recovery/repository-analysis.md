# Story 0281 - Repository Analysis

## Statut

**ANALYSIS APPROVED BY OWNER — 2026-12-03.**

Le propriétaire a explicitement approuvé cette analyse le 2026-12-03. Cette
approbation autorisait l'Implementation Planning, pas l'implémentation.

## Contexte et sources

### DevLog

Le Story Agent DevLog a été invoqué avec la clé d'idempotence
`new-mcp-runtime-recovery-story-context-2026-12-03`, épinglé à la révision
`1956f7059f56a61a030758fe788ae2c35b4508b5`. La tâche
`299be4a8-7eb3-4892-a002-8e4c5f928abd` est terminée après reprise avec la même
requête et la même clé.

Le contexte a contribué les contraintes pertinentes suivantes :

- ADR-081 impose un retry borné, explicitement classifié, et l'absence de rejeu
  par défaut quand le résultat est ambigu.
- Story 0172 documente le comportement conservateur accepté en cas d'échec
  d'authentification avec plusieurs opérations actives.
- L'Epic indique toujours « implementation not authorized ».
- La récupération du bearer transport reste distincte de l'identité, de la
  délégation et des credentials provider.

Limites : fraîcheur `PARTIALLY_FRESH/STALE`, révision de base du projet au
2026-11-28, contexte budgeté et tronqué (11 993/12 000 tokens, contenu
d'enrichissement incomplet). Le résultat donne une confiance faible et signale
explicitement l'absence d'extraits complets de Story 0216, du runtime et des
tests. Les conclusions ci-dessous sont donc vérifiées contre le dépôt courant;
le contexte DevLog sert à réduire le champ de recherche, pas à établir l'état
physique actuel.

### Sources du dépôt vérifiées

- Epic `mcp-error-resilience-policy`.
- ADR-077, ADR-078 et ADR-081.
- Stories 0172, 0174, 0212, 0214 et 0216, incluant les rapports/analyses/plans
  disponibles.
- `tools/devlog_mcp/runtime.py`.
- `tools/devlog_mcp/tests/test_runtime.py`.
- `tools/devlog_mcp/status.py` et `TOOLS.md` comme surfaces à considérer.
- État Git, branche et HEAD.

## État du dépôt et gouvernance

- Branche : `story/0280-agent-e2e-functional-validation`.
- HEAD : `1956f7059f56a61a030758fe788ae2c35b4508b5`.
- Le worktree contenait déjà un Epic modifié et le dossier non suivi Story 0280
  avant la création de cette Story; ces changements ont été préservés.
- Story 0281 a été enregistrée dans DevLog sous l'identifiant
  `a4c193e8-d666-4d5c-9dcc-1af5ab6da1c8`, statut `REGISTERED`. L'enregistrement
  n'est ni une approbation d'analyse/plan, ni une autorisation d'implémentation.
- L'Epic de résilience demeure explicitement sans autorisation
  d'implémentation.
- Les artefacts de Story 0212 se contredisent : son `story.md` dit
  « IMPLEMENTED - AWAITING HUMAN REVIEW » et rapporte une autorisation, son
  `implementation-plan.md` comporte une section antérieure « authorized » mais
  finit par « Implementation non autorisée », et son `repository-analysis.md`
  dit également que l'implémentation n'est pas autorisée. Cette contradiction
  ne peut pas être résolue par cette Story ni par inférence.

## Comportement existant

### Runtime Python

- `RuntimeSession.retry_authentication` ne tente qu'un retry autorisé, renouvelle
  le bearer, remplace le child et renvoie la requête à travers la génération
  courante. Si le renouvellement échoue, l'opération est terminalisée et le
  child est arrêté.
- `renew_if_needed` refuse le renouvellement avec plusieurs opérations actives
  (`tools/devlog_mcp/runtime.py`, autour des lignes 1478-1516).
- Le test
  `test_two_outstanding_operations_blocks_renewal_on_auth_failure`
  vérifie la barrière : une opération devient `FAILED/MCP_REAUTH_REQUIRED`,
  l'autre `INTERRUPTED/MCP_INSTANCE_STOPPING`, puis les réservations sont
  libérées (`tools/devlog_mcp/tests/test_runtime.py`, lignes 2630-2701).
- `supervise_child` observe l'enfant. Lorsqu'il a terminé sans arrêt demandé et
  sans renouvellement en cours, il scelle la décision terminale et revient au
  finaliseur; il ne redémarre pas spontanément l'enfant (`runtime.py`, lignes
  1730-1755).
- `finalize_owned_session` termine/récolte l'enfant, interrompt les opérations
  en attente, enregistre l'événement de sortie et termine l'instance
  (`runtime.py`, lignes 1786-1809).
- La fermeture de STDIN demande l'arrêt; l'instance ne survit pas à la perte de
  son flux protocolaire. La disparition du parent déclenche également un arrêt
  de l'enfant dont l'ownership est suivi.
- Le remplacement d'enfant et le replay du handshake existent déjà dans le
  chemin normal de renouvellement. Ce mécanisme n'est pas un superviseur général
  et ne constitue pas un contrat de reprise après toute sortie imprévue.

### Tests et validation antérieurs

- Story 0172 a accepté comme limitation le blocage de renouvellement à plusieurs
  opérations actives et ses transitions terminales.
- Story 0216 a rendu traçables des scénarios provider-free de classification,
  retry et sécurité du rejeu; son rapport dit que cette matrice n'a pas trouvé
  de régression et n'a requis aucun changement de production.
- Le rapport 0216 cite déjà la couverture de génération, concurrence,
  terminalisation et arrêt, mais ne spécifie pas de relance automatique après
  sortie inattendue du child ou de conservation des opérations après perte du
  processus.
- Les tests existants sont des preuves locales déterministes; ils ne prouvent
  pas le comportement d'un client MCP hôte ou d'un environnement live.

## Contraintes architecturales et risques

1. Story 0172 reste l'autorité sur ownership, générations, arrêt et transitions
   terminales. Un démarrage de remplacement doit être sérialisé et ne peut
   cibler qu'un child dont l'ownership est prouvée.
2. ADR-081 interdit le retry par défaut et exige catégorie, budget, contexte,
   backoff et condition d'idempotence explicitement définis.
3. Story 0214 précise qu'un `operationId` local n'est pas une garantie durable
   d'idempotence. Un résultat potentiellement exécuté mais sans réponse ne peut
   être rejoué sans déduplication autoritaire.
4. Attendre la fin d'appels actifs, les interrompre ou les laisser survivre à
   une nouvelle génération sont des choix de sémantique observables; aucun n'est
   une modification mécanique sans décision.
5. La fermeture STDIN et la disparition du processus parent sont des frontières
   de cycle de vie établies. Leur traitement ne doit pas être changé au nom de
   la disponibilité enfant.
6. OpenCode ou un autre hôte peut avoir sa propre politique de reconnexion; elle
   ne répare pas automatiquement un processus enfant maintenu en vie et ne peut
   être présumée à partir d'un rapport de client.
7. Les diagnostics ne doivent exposer ni bearer, ni payload, ni réponse brute,
   et STDOUT doit rester exclusivement dédié au protocole.

## Évaluation du périmètre proposé

La nouvelle Story est justifiée comme successeur d'analyse et de spécification,
pas comme dérogation implicite à 0172/0212/ADR-081. Son périmètre doit rester sur
la récupération locale, les transitions d'état, l'ownership, les limites de
reprise et une matrice de tests déterministes.

Les éléments « mettre les nouvelles requêtes en attente » ou « laisser les
opérations actives se terminer » du plan de résilience précédent sont des
hypothèses, pas des décisions acceptées. Une attente/queue, un changement de la
barrière fail-closed, ou une reprise des opérations actives doit être explicitée
dans l'Implementation Plan et approuvée séparément. Aucun de ces comportements
n'est inclus comme exigence décidée dans la Story 0281.

Une relance automatique peut être examinée seulement pour un child terminé
avant toute opération ou dans un état où l'absence d'opération ambiguë est
prouvée. Les critères exacts, budgets et conséquences pour le client restent à
définir dans l'Implementation Plan après approbation de cette analyse.

## Fichiers et surfaces susceptibles d'être affectés

À confirmer au stade Implementation Planning, sans engagement d'édition :

- `tools/devlog_mcp/runtime.py`.
- `tools/devlog_mcp/tests/test_runtime.py`.
- `tools/devlog_mcp/status.py` et tests associés, si la nouvelle taxonomie doit
  être visible.
- `TOOLS.md`, si une action opérateur ou une limite de récupération change.

Java Core, identité/délégation, credentials provider, configuration locale
Claude/OpenCode et adaptateurs Java ne sont pas dans le périmètre par défaut.

## Décisions et inconnues à résoudre dans l'Implementation Plan

1. Quel ensemble de pannes de child est effectivement récupérable et avec quelle
   condition prouvable d'absence d'effet ou d'opérations ambiguës?
2. Quel comportement est autorisé pour les nouvelles requêtes pendant une
   récupération : refus immédiat ou attente bornée? Cette attente est-elle une
   queue interdite par l'Epic ou une simple synchronisation locale à décider?
3. Quel comportement est autorisé envers les opérations actives lors d'une
   erreur d'authentification et lors d'une sortie inattendue du child?
4. Quelles bornes de tentatives, délai, backoff et handshake s'appliquent, sans
   conflit avec les budgets déjà établis?
5. Quel événement terminal et quelle action client sont exposés pour les
   pannes non récupérables ou `UNKNOWN`?
6. Comment réconcilier le statut de l'Epic et les affirmations contradictoires
   des artefacts 0212 avant tout changement de production?
7. La portée inclut-elle uniquement le runtime enfant ou également une
   documentation explicite du contrat de reconnexion côté hôte? Aucun changement
   hôte n'est proposé.

## Proposition de validation ultérieure

Après approbation de l'analyse et du plan, prévoir des tests provider-free avec
doubles contrôlés pour : sortie enfant avant initialisation, sortie après
initialisation sans opération active, sortie avec lecture active, sortie avec
mutation/résultat ambigu, expiration transport avec une et plusieurs opérations
actives, échec de démarrage/handshake, arrêt concurrent, réponse ancienne,
ownership incertaine, budget épuisé et redaction. Pour chacun, `UNKNOWN` ou
`NOT_EVALUATED` reste un échec/non-résultat, jamais un succès.

Aucun de ces tests n'a été exécuté dans le cadre de cette analyse.

## Conclusion

Le runtime possède déjà un renouvellement, un remplacement de child et un
replay d'authentification strictement borné dans certains chemins; il n'a pas de
relance générale après une sortie imprévue, et la perte du flux stdio ou du
parent termine l'instance. La barrière avec plusieurs opérations actives est
intentionnelle et acceptée historiquement. Améliorer la disponibilité peut être
possible pour des états sans opération ambiguë, mais toute reprise au-delà
requiert des décisions de sémantique, d'idempotence et de budget.

DevLog a été consulté et repris avec la même clé, mais son résultat demeure
partiellement frais et tronqué. Les conclusions physiques ci-dessus proviennent
du dépôt au HEAD indiqué et restent prioritaires.

**Décision : l'analyse a été approuvée par le propriétaire le 2026-12-03.**
L'Implementation Plan a ensuite été préparé et approuvé séparément. L'autorisation
d'implémentation est consignée dans l'Implementation Plan; l'Epic et les artefacts
0212 n'ont pas été réécrits.
