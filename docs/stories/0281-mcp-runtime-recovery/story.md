# Story 0281 - Récupération contrôlée du runtime MCP

## Statut

**ACCEPTED BY OWNER — DELIVERY MERGED; DEVLOG CLOSURE NOT RECHECKED.**

Cette Story spécifie une récupération bornée après une défaillance du runtime
MCP local ou de son processus enfant. L'implémentation autorisée a été acceptée
par le propriétaire le 2026-12-03. Les changements résiduels compatibles et
documents associés ont été livrés par PR #286, fusionnée le 2026-12-04
(commit de merge `e779d0233ed114f1bc7789ac22c66b27219109bf`; commit de
livraison `610e3cc6612885ee238b6b98d4130f23a6efb950`). La dernière information
DevLog disponible avant cette fusion indiquait `IN_PROGRESS`; son état actuel
n'a pas été revérifié.

Le propriétaire a explicitement autorisé le 2026-12-04 l'assemblage, le commit,
le push et la fusion de ce lot. Cette autorisation ne modifie pas l'acceptation
fonctionnelle de la Story ni les décisions de portée.

Le propriétaire a approuvé le Repository Analysis, puis l'Implementation Plan
révisé, et a explicitement autorisé l'implémentation le 2026-12-03. L'implémentation
a ensuite été acceptée par le propriétaire le 2026-12-03; cette
autorisation concerne Story 0281 uniquement; elle ne modifie ni l'Epic ni
l'autorisation d'autres Stories. L'acceptation fonctionnelle reste distincte.

## Objectif

Rendre les pannes récupérables du runtime MCP local explicables et récupérables
lorsque cela peut être fait sans compromettre l'identité des opérations, leur
résultat, l'ownership du processus, l'intégrité stdio ni les garanties
d'idempotence.

La Story doit déterminer quelles défaillances peuvent être récupérées dans le
processus parent existant, lesquelles exigent une action du client MCP, et
lesquelles doivent rester terminales. Elle ne présume pas qu'une opération en
cours peut être mise en attente, rejouée ou survivre à un remplacement de
processus.

## Problème

Le runtime sait renouveler le bearer et remplacer son enfant dans les chemins
déjà spécifiés. Il échoue toutefois de façon terminale dans certains cas, dont
un échec d'authentification pendant plusieurs opérations actives. Les tests
couvrent explicitement cette barrière : une opération reçoit
`MCP_REAUTH_REQUIRED`, l'instance s'arrête et les autres opérations actives
sont interrompues. Le superviseur détecte également la sortie de l'enfant,
tandis qu'une fermeture de STDIN entraîne l'arrêt du runtime.

L'amélioration de la disponibilité ne peut pas consister à supprimer ces
barrières sans contrat : un client peut avoir perdu la réponse d'une mutation,
une génération remplacée peut encore répondre, ou le propriétaire du processus
peut être incertain. Les décisions de reprise, d'attente et de terminalisation
doivent donc être définies avant tout changement de comportement.

## Artefacts gouvernants

- Epic `mcp-error-resilience-policy`.
- ADR-077 - MCP Actor Identity and Human Delegation Boundary.
- ADR-078 - DevLog Internal Agent and External Agent Client Identity.
- ADR-081 - MCP Error Classification, Retry and Idempotency Policy.
- Story 0172 - MCP Runtime Observability and Instance Lifecycle.
- Story 0174 - MCP Transport Bearer Renewal and Session Reconnection.
- Story 0212 - Retry et renouvellement du runtime MCP.
- Story 0214 - Idempotence et sécurité du rejeu MCP.
- Story 0216 - Validation de résilience MCP.

## Périmètre IN

- Inventorier et classifier les défaillances du runtime parent, du processus
  enfant, du renouvellement et du flux stdio selon leur récupérabilité.
- Définir les transitions d'état et le comportement visible par l'appelant pour
  une récupération réussie, refusée, expirée ou indéterminée.
- Déterminer le traitement des opérations actives lors d'une authentification
  expirée ou d'une sortie imprévue de l'enfant, sans affaiblir les garanties
  établies par Story 0172.
- Définir les conditions d'ownership, génération, arrêt et capacité de reprise
  nécessaires avant tout redémarrage de l'enfant.
- Définir si les nouvelles requêtes doivent attendre, échouer ou être refusées
  pendant une récupération; toute attente doit avoir des limites explicites.
- Distinguer récupération du processus enfant de récupération du processus
  lanceur et de reconnexion effectuée par un client hôte.
- Définir une matrice de scénarios provider-free, des résultats attendus et les
  diagnostics associés avant l'implémentation.
- Identifier les changements minimaux éventuels au runtime, au status/doctor,
  aux tests et à la documentation opérateur.
- Préserver et documenter les inconnues lorsqu'une issue ne peut être déterminée.

## Périmètre OUT

- Modifier l'identité technique ou humaine, la délégation ou les credentials
  provider.
- Renouveler une délégation humaine ou modifier les règles Core d'autorisation.
- Ajouter une queue durable, un broker, un superviseur générique ou un circuit
  breaker durable.
- Rejouer une mutation ou une opération au résultat ambigu sans garantie
  d'idempotence et de déduplication autoritaire.
- Introduire une politique concurrente de retry dans Java MCP et Python.
- Promettre la reconnexion automatique de Claude, OpenCode ou d'un autre hôte,
  ou modifier leurs implémentations.
- Modifier des configurations locales client pendant l'analyse.
- Exécuter des scénarios live avec credentials, provider ou services distants.
- Corriger implicitement des findings de Story 0216.

## Invariants

1. ADR-081 et les invariants de Story 0172 restent applicables : réservation
   logique unique, `operationId` stable pour un retry autorisé, anciennes
   générations ignorées, terminalisation unique, arrêt prioritaire et fail-closed
   lorsque l'ownership ou l'autorisation ne peut être prouvée.
2. Une erreur Core, de délégation ou de provider ne devient jamais une expiration
   d'authentification transport par inférence.
3. La reprise d'un processus ne prouve pas l'idempotence d'une opération.
4. Une opération au résultat ambigu n'est jamais rejouée par défaut.
5. Un remplacement d'enfant ne doit ni perdre silencieusement les réponses, ni
   laisser une ancienne génération terminer l'opération courante.
6. La fermeture de STDIN et la disparition du processus parent sont traitées
   selon les frontières de cycle de vie établies; elles ne sont pas assimilées à
   une panne enfant récupérable.
7. Aucun retry illimité, attente non bornée ou démarrage concurrent d'enfants
   n'est permis.
8. Les diagnostics sont bornés et n'exposent ni secrets, ni payloads, ni contenu
   brut de réponse.
9. `UNKNOWN` et `NOT_EVALUATED` ne comptent pas comme des scénarios réussis.
10. Aucune modification de comportement de production n'est autorisée par cette
    Story seule.

## Critères d'acceptation proposés

### AC-1 — Matrice de défaillances et récupérabilité

Une matrice documente au minimum : échec de renouvellement avec une ou plusieurs
opérations actives, sortie inattendue de l'enfant, échec de démarrage ou de
handshake, fermeture STDIN, disparition du parent, réponse d'une ancienne
génération et échec Core non lié au transport. Chaque scénario a une
classification `RECOVERABLE`, `TERMINAL` ou `UNKNOWN`, une raison et une action
attendue; `UNKNOWN` n'est pas compté comme réussite.

### AC-2 — Décision sur les opérations actives

Le Repository Analysis et l'Implementation Plan confrontent explicitement la
récupération souhaitée aux contrats des Stories 0172, 0212 et 0214. Toute
proposition de laisser finir, d'attendre, d'interrompre ou de rejouer une
opération identifie les garanties requises, les cas ambigus et la décision
humaine à obtenir. Aucune garantie n'est déduite d'un `operationId` local.

### AC-3 — Récupération bornée et ownership

Toute récupération éventuellement autorisée possède des bornes mesurables,
empêche les remplacements concurrents et exige la preuve d'ownership du child.
L'arrêt, la perte d'ownership ou l'épuisement du budget produit une transition
terminale déterministe.

### AC-4 — Intégrité protocolaire et génération

La stratégie proposée préserve STDOUT exclusivement pour MCP, ignore les
réponses d'anciennes générations et ne crée pas de transitions terminales
dupliquées. Les scénarios ne pouvant être prouvés échouent de façon explicable.

### AC-5 — Sûreté du rejeu

Les lectures sûres, opérations explicitement idempotentes, mutations et
résultats ambigus sont distingués. Aucun redémarrage ne rejoue implicitement
une requête; un éventuel retry exige une autorité unique, un budget explicite et
une garantie d'idempotence vérifiable.

### AC-6 — Diagnostics et procédure de récupération

Les diagnostics proposés distinguent le processus en panne, le renouvellement,
le handshake, l'arrêt demandé et l'action client requise. Ils sont bornés,
redactés et ne contiennent aucun secret ni payload. Les procédures opérateur
n'affirment pas qu'un client hôte se reconnecte automatiquement sans preuve.

### AC-7 — Validation déterministe

L'Implementation Plan définit des tests provider-free pour chaque scénario de
la matrice, couvrant concurrence, arrêt, génération, ownership, terminalisation,
rejeu et redaction. Le plan distingue tests unitaires, tests d'intégration
contrôlée et toute validation non autorisée ou non applicable.

### AC-8 — Gates d'implémentation explicites

La Story réconcilie son autorisation avec l'état de l'Epic, actuellement
« implementation not authorized », et les artefacts 0212 qui contiennent des
statuts contradictoires. Aucun changement de code n'a lieu avant approbation
humaine du Repository Analysis, approbation humaine de l'Implementation Plan et
autorisation d'implémentation explicite.

## Décisions humaines et statut

Décisions de cadrage confirmées le 2026-12-03 et détaillées dans
`implementation-plan.md` :

1. Inclure la récupération face aux opérations concurrentes.
2. Autoriser une fenêtre de drainage de 15 secondes.
3. Appliquer le backpressure borné aux nouvelles trames STDIN pendant la
   récupération.
4. Réviser pour ce scénario précis la limitation acceptée dans Story 0172 :
   laisser terminer les opérations déjà actives, puis renouveler au plus une
   fois et rejouer au plus une fois uniquement les opérations déjà autorisées au
   retry.

Les mutations non idempotentes, opérations sans erreur transport reconnue et
résultats ambigus restent non rejoués. `UNKNOWN`/`NOT_EVALUATED` ne comptent
jamais comme réussites.

L'approbation du plan et l'autorisation d'implémentation sont consignées dans
l'Implementation Plan. L'état contradictoire de Story 0212 et celui de l'Epic
restent non résolus et n'ont pas été réécrits. Aucun changement hôte
Claude/OpenCode n'est dans le périmètre.

## Workflow et gates

1. Repository Analysis de cette Story, avec réconciliation DevLog et dépôt.
2. Approbation humaine du Repository Analysis.
3. Implementation Plan incluant décisions de concurrence, budgets, matrice et
   validations.
4. Approbation humaine de l'Implementation Plan et autorisation explicite
   d'implémentation.
5. Implémentation minimale et tests ciblés, uniquement après les gates.
6. Réconciliation documentaire, revue indépendante et validation complète.
7. Acceptance humaine de la Story.

La création et l'enregistrement de cette Story ne valent ni approbation du
Repository Analysis, ni approbation de l'Implementation Plan, ni autorisation
d'implémentation, ni acceptance. Les approbations ultérieures sont consignées
dans les artefacts correspondants. L'acceptance demeure un gate humain distinct.

## Rapport d'implémentation

### Changements

- `tools/devlog_mcp/runtime.py` coordonne les échecs d'authentification
  concurrente hors du lecteur STDOUT, laisse les autres appels drainer pendant
  au plus 15 secondes, applique le backpressure STDIN borné, renouvelle une fois
  et ne rejoue que les opérations préalablement éligibles.
- La sortie du child ne déclenche un redémarrage qu'après drainage STDOUT et
  preuve qu'aucune opération/réservation n'est active; cette tentative est
  unique. La fermeture STDIN et la perte du parent restent terminales.
- `tools/devlog_mcp/tests/test_runtime.py` couvre le drainage concurrent, le
  retry sûr unique, le timeout et le redémarrage au repos.
- `TOOLS.md` décrit les limites visibles et l'action opérateur.
- Après revue indépendante, l'admission reste bloquée jusqu'à la publication
  terminale du coordonnateur. Les opérations potentiellement ambiguës reçoivent
  `MCP_RECOVERY_OUTCOME_UNKNOWN`; le runtime termine la session sans synthétiser
  une réponse JSON-RPC ni créer un deuxième chemin d'arrêt depuis l'admission.

### Validation

- `python3 -m unittest tools.devlog_mcp.tests.test_runtime -q` — réussi
  (96 tests).
- `python3 -m unittest discover -s tools/devlog_mcp/tests -q` — réussi
  (119 tests); des `ResourceWarning` signalent des descripteurs de
  processus non fermés pendant les tests de déploiement/runtime.
- Six tests ciblés de regroupement, admission/cleanup, ordre du backpressure,
  arrêt en drainage et réponse d'erreur devenue ambiguë — réussis.
- `python3 -m py_compile tools/devlog_mcp/runtime.py tools/devlog_mcp/tests/test_runtime.py`
  — réussi.
- `git diff --check` — réussi.
- Aucun test live/provider, test Java ou comportement de reconnexion hôte n'a
  été exécuté ou revendiqué.

### Gouvernance et limitations

- Acceptance humaine consignée le 2026-12-03.
- PR #286, qui consolide les résidus compatibles, a été fusionnée le
  2026-12-04 (`e779d0233ed114f1bc7789ac22c66b27219109bf`). Le statut DevLog
  n'a pas été revérifié après cette fusion; aucune transition `COMPLETED` n'est
  revendiquée.
- Les incohérences Epic/Story 0212 restent non résolues et non modifiées.
- La revue indépendante a relevé deux findings majeurs; les deux ont été
  traités avant la validation finale, avec tests séquencés pour le regroupement
  de candidates, l'ordre des trames et le nettoyage avant libération de
  l'admission.
- Le contexte DevLog était partiellement frais, tronqué et épinglé à la révision
  de base; l'état physique a été vérifié dans le dépôt courant.

**Statut : accepté par le propriétaire; livraison fusionnée, clôture DevLog non vérifiée.**

## Références de dépôt à vérifier pendant le Repository Analysis

- `tools/devlog_mcp/runtime.py`
- `tools/devlog_mcp/tests/test_runtime.py`
- `tools/devlog_mcp/status.py`
- `TOOLS.md`
- `docs/epics/mcp-error-resilience-policy/epic.md`
- `docs/stories/0172-mcp-runtime-observability-and-instance-lifecycle/story.md`
- `docs/stories/0174-mcp-bearer-renewal/story.md`
- `docs/stories/0212-mcp-runtime-retry-renewal/story.md`
- `docs/stories/0212-mcp-runtime-retry-renewal/repository-analysis.md`
- `docs/stories/0212-mcp-runtime-retry-renewal/implementation-plan.md`
- `docs/stories/0214-mcp-idempotency-replay-safety/story.md`
- `docs/stories/0216-mcp-resilience-validation/story.md`
- `docs/decisions/ADR-081.md`
