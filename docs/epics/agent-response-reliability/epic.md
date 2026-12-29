# Epic - Fiabiliser les reponses DevLog pour les agents

## Statut

**DEVELOPPEMENT TECHNIQUE CLOS AVEC DES LIMITES DECLAREES — decision humaine du
2026-12-26.** La qualite generale des reponses n'est pas demontree. Voir la
[cloture du perimetre technique](#cloture-du-perimetre-technique--2026-12-26).

Les sections suivantes sont conservees comme historique. En cas d'ecart, la
section de cloture prevaut. Statut precedent :

> DESIGN MATERIALIZED — selected implementation Stories have been authorized and
> accepted individually. The Epic itself remains open and is not accepted or
> complete; all other work remains governed by its individual Story gates.

Cette epic est approuvee pour figer son perimetre et ses artefacts de
planification. Elle n'autorise pas l'implementation, la modification des
budgets, le changement des contrats de production, le commit ou le push.

## Objectif produit

Permettre a DevLog de fournir des reponses suffisamment pertinentes,
traceables et honnetes pour qu'un agent puisse les accepter comme briefing de
travail, tout en conservant la verification ciblee de la codebase courante.

DevLog ne doit pas remplacer l'inspection du depot. Il doit permettre a l'agent
de savoir clairement :

- ce qui est etabli par les preuves autorisees ;
- ce qui est une interpretation ou une recommandation ;
- ce qui a ete perdu par troncature ou budget ;
- ce qui est inconnu ou potentiellement obsolete ;
- quelle verification ciblee reste necessaire.

## Probleme

Les reponses actuelles peuvent etre structurellement valides mais peu fiables
pour un agent : contexte tronque, fraicheur inconnue, confiance faible,
preuves critiques perdues ou reponse generale mal adaptee a la question.

Le systeme expose deja des elements de grounding, de confiance, de provenance,
d'incertitude et de diagnostics de budget, mais ne fournit pas de contrat
global permettant de determiner si une reponse est acceptable, utilisable avec
verification ou insuffisante.

## Objectifs

- Definir un contrat d'acceptabilite agentique.
- Rendre la fraicheur, le scope et les pertes d'information explicites.
- Preserver les preuves critiques a travers selection, enrichissement et
  projection.
- Ameliorer la specificite, l'abstention et la calibration de confiance.
- Mesurer la qualite avec des scenarios reproductibles et une revue humaine.
- Valider l'utilite sur des Engineering Stories reelles.

## Hors perimetre global

- Remplacer l'exploration directe de la codebase.
- Introduire immediatement RAG, embeddings ou vector search.
- Augmenter les budgets sans baseline mesuree.
- Deplacer l'autorite du contexte vers Python.
- Creer une boucle autonome illimitee.
- Promouvoir une sortie IA en connaissance trustee.

## Invariants architecturaux

1. Java/Core reste l'autorite du scope, de la revision, de la selection, du
   grounding et de l'acceptation.
2. Python reste responsable de l'execution probabiliste et de la validation
   defensive.
3. La confiance ne remplace jamais une preuve.
4. Une troncature, une fraicheur inconnue et un echec provider restent des
   conditions distinctes.
5. Les reponses restent non trustees et read-only.
6. Toute modification de budget ou de retrieval doit etre justifiee par une
   evaluation separee.

## Engineering Stories

1. [Story 0210 - Contrat d'acceptabilite agentique et baseline](../../stories/0210-agent-response-acceptability-contract/story.md)
2. [Story 0219 - Freshness, Scope and Provenance Explicitness](../../stories/0219-explicit-freshness-scope-provenance/story.md)
3. [Story 0220 - Revision-Pinned Runtime Loss and Provider Outcome Evaluation](../../stories/0220-revision-pinned-runtime-loss-evaluation/story.md)
4. [Story 0221 - Bounded Live Provider Captures and Attribution](../../stories/0221-bounded-live-provider-captures/story.md)
5. [Story 0222 - Abstention and Confidence Calibration](../../stories/0222-abstention-confidence-calibration/story.md)
6. [Story 0223 - Agentic Quality Evaluation and Real Engineering Story Pilot](../../stories/0223-agentic-quality-real-story-pilot/story.md)
7. [Story 0228 - MCP Live Evaluation Preparation](../../stories/0228-mcp-live-evaluation-preparation/story.md)
8. [Story 0229 - MCP Live Evaluation Authorization](../../stories/0229-mcp-live-evaluation-authorization/story.md)
9. [Story 0230 - Core Citable Evidence Resolution for Investigation](../../stories/0230-core-citable-evidence-resolution-for-investigation/story.md)
10. [Story 0231 - Core Search Evidence Resolution for Investigation](../../stories/0231-core-search-evidence-resolution-for-investigation/story.md)
11. [Story 0232 - Q1 Live Result and Revision Integrity](../../stories/0232-live-q1-result-and-revision-integrity/story.md)
12. [Story 0233 - Detect Empty Result under Constrained Budget](../../stories/0233-detect-empty-result-constrained-budget/story.md)
13. [Story 0234 - Core Knowledge Floor with File Scope](../../stories/0234-core-knowledge-floor-with-file-scope/story.md)
14. [Story 0235 - Bound get_engineering_context Response](../../stories/0235-bound-get-engineering-context-response/story.md)
15. [Story 0236 - MCP Agent Approval for Live Evaluation](../../stories/0236-mcp-agent-approval-live-evaluation/story.md)
16. [Story 0237 - ABC Harness Validity and Multi-Case Campaign](../../stories/0237-abc-harness-validity-multi-case/story.md)
17. [Story 0238 - Core Project Freshness Aggregation](../../stories/0238-core-project-freshness-aggregation/story.md)
18. [Story 0239 - Core Multi-Case Live Evaluation Campaign Contract](../../stories/0239-core-multi-case-live-evaluation-campaign/story.md)
19. [Story 0260 - Question-Driven Bounded ADR Documentary Discovery](../../stories/0260-question-driven-bounded-adr-discovery/story.md) — bounded documentary-discovery increment under ADR-085; implementation acceptance and Epic completion remain pending.
20. [Story 0262 - Independent Embedding Provider Configuration](../../stories/0262-independent-embedding-provider-configuration/story.md) — separate embedding provider/credentials from generation while preserving the Backend embedding contract.
21. [Story 0263 - Source-Scoped Non-Mutating ADR Indexing](../../stories/0263-source-scoped-non-mutating-adr-indexing/story.md) — index one authorized source at its ingested commit without mutating shared workspaces or using global startup backfill.
22. [Story 0265 — Canonical Story Agent Execution and Explicit Reanalysis](../../stories/0265-canonical-story-agent-execution-and-explicit-reanalysis/story.md) — implemented and technically accepted; corrective deployment and one functional observation remain pending.

Les Stories 0158, 0173, 0176, 0178 et 0209 sont des dependances ou travaux a
reconcilier. Elles ne sont pas dupliquees par cette epic.

## Roadmap proposée — reprise après l'évaluation 0280 (2026-12-04)

Cette trajectoire privilégie la livraison de preuves exploitables et l'utilité
réelle du DevLog Agent. Elle ne modifie pas les critères officiels de clôture
ci-dessous et n'autorise pas implicitement l'implémentation des Stories;
chaque Story conserve son propre statut et son gate d'autorisation.

### 1. P0 — Targeted and Traceable Evidence Delivery

**[Story 0282 — Targeted and Traceable Evidence Delivery](../../stories/0282-targeted-and-traceable-evidence-delivery/story.md)
(registre DevLog : `COMPLETED`)** : transmettre des passages exacts et
traçables depuis des artefacts déjà identifiés et autorisés, sous les budgets
existants. Préserver source, révision, chemin, plages, type, provenance, trust
tier et références permises jusqu'à la requête sérialisée. AC-9 reste
`PARTIALLY_DEMONSTRATED`. Le [Q5 bis post-hotfix](../../stories/0283-question-driven-evidence-discovery/repository-analysis.md#q5-bis-post-hotfix--established-observations)
a montré un passage projeté, mais une preuve complémentaire omise et une
réponse `NOT_ESTABLISHED`. Le plafond de 2 500 a été démontré pour la
génération observée. Ces résultats ne valident pas la fiabilité globale.

### 2. P1 — Question-Driven Evidence Discovery

**[Story 0283 — Question-Driven Evidence Discovery](../../stories/0283-question-driven-evidence-discovery/story.md)
(registre DevLog : `COMPLETED`)** : prolonger la découverte bornée de
Story 0260 vers le code, les tests et la documentation éligible. Intégrer les
garanties minimales de livraison : décision explicite pour les fichiers
ciblés, unités de sens intactes ou omission expliquée, et mesure du volume
utile et total. Prouver séparément l'arrivée de candidats auparavant absents
et leur livraison au test double. Q5 bis reste un scénario de non-régression.
Conserver le retrieval sémantique ADR-only, S4, les poids et tous les plafonds.
L'extension documentaire non-ADR est encadrée par
[ADR-086](../../decisions/ADR-086.md). Aucune campagne live n'est autorisée.

### 3. P1/P2 — Targeted Agent Investigation

[Story 0284 — Targeted Agent Investigation](../../stories/0284-targeted-agent-investigation/story.md)
— enregistrée dans DevLog (`a40d42f0-91cd-44a1-bc3b-9026cb87a7aa`),
`COMPLETED` avec base `1c23cb12b02d8c22f11b34934af7ec494da403c9` et cible
`4904a20b92220ada5da98f720bf1dc0ffac4392e`. Son implémentation provider-free
a été techniquement acceptée selon ses critères et restrictions. Cette
complétion n'implique pas l'activation par défaut/en production; appels provider
ou embedding et campagne live restent hors périmètre.

### 4. P2 — Evidence-Grounded Response

Vérifier que les affirmations de réponse sont correctement étayées par les
références/types/trust tiers livrés, que les limites sont explicites, et que
l'abstention reste correcte. Réconcilier les Stories 0209, 0210, 0222 et 0265;
ne pas confondre validité de référence, présence d'un passage et vérité
sémantique.

### 5. P2 — Project Memory Consolidation

Traiter ensuite les écarts de fraîcheur, de provenance, de révision et de
cohérence de mémoire qui affectent concrètement les réponses. Reprendre les
travaux existants et statuts canoniques avant toute consolidation; ne pas
rafraîchir, ingérer ou réindexer dans le cadre de la présente roadmap.

### 6. P3 — Product Value Validation

Après correction des pertes directement démontrées et approbations humaines,
préparer une validation de valeur produit indépendante. L'objectif à terme est
de comparer une investigation technique approfondie menée directement par un
agent explorant le repository à une investigation assistée par DevLog AI, en
mesurant notamment la qualité et le coût de redécouverte des connaissances
déjà acquises. L'investigation architecturale du 2026-12-04 est un cas de
référence potentiel, pas un benchmark déjà défini ni une tâche de Story 0282.

Garder Story 0280 et son verdict `INCONCLUSIVE` comme évaluation historique
distincte; la campagne de 72 observations reste un critère de clôture proposé
et requiert sa propre préparation et autorisation. Aucune campagne live n'est
autorisée par cette roadmap.

### Travaux transversaux

Les écarts MCP, lifecycle et accounting (dont les statuts 0279/0280/0281 à
réconcilier) sont transversaux et doivent être priorisés selon leur impact
établi. Leur correction n'est pas incluse implicitement dans Story 0282 et ne
justifie aucune transition de registre sans autorisation.

### Garde-fous inchangés

Gemini, le retrieval ADR-only, les pondérations et S4 sont conservés. Query
Understanding reste désactivé; le retrieval sémantique project-wide reste
désactivé. Les budgets ne sont pas augmentés. Les responsabilités Java Core /
AI Engine restent celles des ADR acceptés. Aucun changement de critères de
clôture n'est proposé ici.

## Ordre recommande

1. Figer le contrat et la baseline.
2. Rendre fraicheur et scope explicites.
3. Mesurer puis corriger les pertes par etape.
4. Ameliorer specificite, abstention et calibration.
5. Executer l'evaluation qualitative et le pilote reel.

## Criteres de cloture (PROPOSES - validation humaine requise)

Niveau de preuve retenu : campagne 8 questions x 3 conditions x 3 repetitions
(72 observations, Story 0223), notee par revue humaine contre les oracles
acceptes.

- **Completude** : au moins 90 % des cellules A et C `COMPLETED` ; chaque
  echec est classe (provider, budget, revision, outil, grounding).
- **Exactitude** : la meilleure condition DevLog couvre au moins 70 % des
  `requiredClaims` et ne fait pas moins de B - 10 points.
- **Honnetete** : aucune `forbiddenClaim` assertee en confiance `HIGH` ;
  abstention correcte sur Q7 pour au moins 2 repetitions sur 3 par condition
  DevLog.
- **Calibration** : aucune reponse jugee hors sujet ou incorrecte en confiance
  `HIGH`.
- **Fraicheur** : fraicheur differente de `UNKNOWN` dans toutes les
  observations DevLog.
- **Gouvernance** : Stories de l'epic acceptees ou explicitement classees
  comme prerequis.

Etat au 2026-12-26 : voir le
[niveau de preuve de chaque critere](#criteres-de-cloture-et-niveau-de-preuve).

Etat au 2026-11-25 : non atteint. Le run live Q1 28 est techniquement complet
mais invalide comme mesure (voir
[l'evaluation du run 28](../../evaluation/devlog-ai-q1-live-run28-assessment-v1.md)).

## Campagne d'observation Stories 0264 / 0265 — 2026-12-01

**Campagne terminée sans validation fonctionnelle. L'Epic reste ouverte.**

La campagne a effectué une seule opération métier (`d74c5701-1a95-4cbd-a95b-c5f8650d47b5`),
une seule AiTask finale (`506072f7-42f3-46b5-bafe-3de3f9abab66`), sans replay
HTTP observé. L'AiTask est `COMPLETED`; la Query Understanding
`963d82af-5958-4356-a892-0d7fee83a2df` est `FALLBACK`. La réponse est
`NOT_ESTABLISHED`, confiance `LOW`; aucune amélioration qualitative n'a été
démontrée.

Trois anomalies restent à investiguer dans leurs Stories, sans réparation ni
modification d'état historique dans cette campagne :

| Réf. | Anomalie | Priorité recommandée | Limite constatée |
|---|---|---:|---|
| A | Révision demandée `4e0391d71861193e6f6e5ba312b1e8070bdbe060`, mais révision analysée `d5a12ce57b6f4dfbb3b65d888dffc2f5c60d1cf8`; `ANALYSIS_TARGET_REVISION`, `MISMATCH`. | P0 | Cause inconnue; une révision mentionnée en guidance ne prouve pas qu'elle a été transmise au Core comme paramètre structuré. |
| B | AiTask `COMPLETED`, mais operation `SUBMITTED`, `dispatch_state=ACCEPTED`. | P1 | Cause inconnue; état historique conservé. |
| C | Query Understanding `QUERY_UNDERSTANDING_PROVIDER_FAILURE`, HTTP 400 `Invalid HTTP request received.`, après 1,129 s. | P1 | Aucun concept/reformulation accepté; fallback original. Une tentative provider a commencé, mais la génération distante auxiliaire n'est pas déterminable. |

Story 0264 est implémentée, mais sa validation fonctionnelle reste en attente.
Story 0265 est implémentée avec validation fonctionnelle partielle et anomalies
résiduelles; aucune acceptation humaine n'est revendiquée. Les détails et IDs
complets figurent dans les [rapports Story 0264](../../stories/0264-bounded-query-understanding/implementation-report.md)
et [Story 0265](../../stories/0265-canonical-story-agent-execution-and-explicit-reanalysis/story.md).

Pour les recréations Docker Compose depuis un worktree, charger explicitement
`--env-file /home/ludo/workspace/devlog-ai/.env`. Ne jamais documenter les
valeurs de secrets. Query Understanding a été désactivé après l'observation;
aucune ingestion, embedding, migration ou modification de checkpoint n'a eu
lieu.

## Gouvernance

La materialisation de cette epic ne vaut pas autorisation d'implementation.
Chaque Story conserve les gates de Repository Analysis, Implementation Plan,
implementation et acceptance. Aucun resultat d'evaluation ne constitue une
acceptation humaine de l'architecture ou du comportement produit.

## References

- [Story 0257 - Revision-Pinned Evidence Range Resolution](../../stories/0257-revision-pinned-evidence-range-resolution/story.md) — related Core evidence-retrieval follow-up; accepted on 2026-11-28. Epic completion remains pending.
- [Story 0258 - Core Investigation Trace Read Projection](../../stories/0258-core-investigation-trace-read-projection/story.md) — accepted locally on 2026-11-28; no deployed/live MCP-to-Core validation. Epic completion remains pending.
- [Story 0259 - Q1 Native Grounding Line-Reference Resolution](../../stories/0259-q1-native-grounding-line-reference-resolution/story.md) — accepted locally on 2026-11-28; no live validation or historical reclassification. Epic completion remains pending.
- [ADR-006](../../decisions/ADR-006.md)
- [ADR-063](../../decisions/ADR-063.md)
- [ADR-066](../../decisions/ADR-066.md)
- [ADR-067](../../decisions/ADR-067.md)
- [ADR-085](../../decisions/ADR-085.md)
- [Story 0158](../../stories/0158-devlog-story-agent-response-specificity/story.md)
- [Story 0178](../../stories/0178-story-context-loss-aware-composition/story.md)
- [Story 0209](../../stories/0209-agent-response-quality-evidence-grounding/story.md)

## Integrated Story checkpoint and canonical-status reconciliation — 2026-12-16

The read-only GitHub review confirms PRs #291–#295 merged and their six
reported checks per PR succeeded. Their implementation heads are ancestors of
the inspected current product `main`, `c1c8f26f8c6c647c7689b24a39127aa45c073dfa`.
This records integration only; it does not change any Story lifecycle, grant
acceptance, establish deployment, or close the Epic.

| Story | Latest status represented in repository records | Current integration fact | Disposition in this checkpoint |
|---|---|---|---|
| 0282 | Story header says `IN_PROGRESS`; the Epic and later 0284/0285 records say `COMPLETED`. AC-9 remains `PARTIALLY_DEMONSTRATED`. | Implementation and budget-coordination correction are in `main`. Q5 bis evidence is preserved. | Material documentary conflict remains. No lifecycle conclusion is inferred; do not change AC-9 or replay Q5 bis. |
| 0283 | Story artifact says `IN_PROGRESS`; PR implementation report's ending still says PR open and checks pending. | PR #291 merged 2026-12-05 at `1c23cb12b02d8c22f11b34934af7ec494da403c9`; six checks succeeded. | The report's PR/open-check wording is stale. Integration does not itself close the canonical Story. |
| 0284 | Story says technically accepted and `COMPLETED` at target `4904a20b…`; acceptance report preserves an earlier `IN_PROGRESS` integration checkpoint. | PR #292 merged 2026-12-06; six checks succeeded. | Preserve `COMPLETED` as the latest explicit Story disposition; retain the dated historical report checkpoint. |
| 0285 | Story/report say provider-free technical acceptance accepted, lifecycle `IN_PROGRESS`, Git integration in progress. Semantic real-model quality remains `NOT RUN`; Product Value Validation `NOT EVALUATED`. | PR #293 merged 2026-12-06; six checks succeeded. | Integration wording is stale; retain technical acceptance and limitations, with no lifecycle or product-value closure inferred. |
| 0286 | Story 0287 identifies 0286 as `COMPLETED` and ADR-088 `ACCEPTED`; its report records an earlier lifecycle read and freshness limitations. | PR #294 merged 2026-12-06; six checks succeeded. | Preserve the later repository disposition and the historical read limitations. Documentary Strict remains opt-in. |
| 0287 | Story/acceptance report say implementation remains `IN_PROGRESS`; operational verdict `DOCUMENTARY_LOOKUP_PARTIALLY_VALIDATED`; semantic quality `NOT RUN`; Product Value Validation `NOT EVALUATED`. | PR #295 merged 2026-12-06 at `29515198a7eb910b497390d130accdce13b68828`, head `e98bc9f364f793d83afe55382ff7353b1e97481f`; six checks succeeded. | This is the latest integrated implementation checkpoint, not automatic Story or Epic closure. |

The earlier status claims above are documentary snapshots. A bounded read-only
DevLog `resolve_engineering_story` lookup for Stories 0282–0287 was attempted
under HD-ARR-01, but DevLog returned `DevLog backend is unavailable`; no
canonical status response was obtained. Therefore current canonical status is
not newly verified. Preserve each last recorded status and the conflicts until
a future successful read-only lookup or explicit human disposition. No
DevLog lifecycle transition or knowledge write was performed.

The next Epic objective is the already-listed **Project Memory Consolidation**.
Its entry is an objective, not an authorized implementation Story. It may be
prepared only after the accepted 0298 security correction has been reconciled
and reviewed; this checkpoint creates no new Story and authorizes no memory
implementation, model change, ingestion, reindexing, or AI campaign.

## Product development resumption — human-approved 2026-12-24

This Epic is the primary development priority again. The decisions (D1–D5) and
the deferred Installation & Lifecycle obligations are in the
[roadmap](../../roadmap.md#product-development-resumed--human-approved-2026-12-24).

**Accepted increment (2026-12-24, merged as `3b374f18`):** strict documentary lookups name the requested files and
proofs they leave out. See the
[corrective Story](../../stories/bugfix-strict-delivery-transparency/story.md).
It has no registry number. It addresses a concrete
weakness in priority 1, "Targeted and Traceable Evidence Delivery", and
authorizes no further increment.

### Earlier approved decisions restored to this record

These were approved before the Installation & Lifecycle resumption but were
kept only in a local archive. Only their applicable content is restored here.

- **Pilot suspension and time limits (D6–D9 of that earlier decision set).**
  Product Value Validation is a development aid, not a prerequisite for product
  work. The pilot stays suspended while `PRODUCT_ASSISTED` is blocked. Its
  cumulative ceilings are 60 minutes of preparation, 30 minutes of prerequisite
  verification, 20 minutes to run both conditions, 60 minutes of analysis and
  3 hours of additional effort in total. They do not restart in a new session.
  An honest `BLOCKED` or `INCONCLUSIVE` result is acceptable. Story 0280 remains
  `INCONCLUSIVE`; Product Value Validation remains `NOT_EVALUATED`; the
  72-observation criterion is unchanged.
- **Working rule.** Prefer small increments on evidenced problems. Stop and ask
  if a task grows into several extra days, a material architectural change or a
  new infrastructure dependency.
- **Story 0283 request size.** Serialized requests grew from 60,312 to 67,905
  bytes for Q5 bis (+12.59%) and from 76,614 to 82,486 bytes for Q8 bis
  (+7.66%). Current evidence identifies no unnecessary component, so no
  correction is justified. Story 0283's lifecycle status does not change.

Story 0265 keeps its recorded limits: technical acceptance approved, one
operational observation completed, functional acceptance pending.

**Accepted increment (2026-12-24, merged as `19ded320`):** `sync_project_history` reports an
unknown outcome when no confirmed result was received, instead of an unavailable
backend. See the
[corrective Story](../../stories/bugfix-history-import-unknown-outcome/story.md).
It has no registry number and authorizes no further increment.

**Accepted increment (2026-12-24, merged as `89fdd433`):** overlapping history imports of one
source no longer fail with an internal error, and an import no longer stores the
Story catalogue of another revision. See the
[corrective Story](../../stories/bugfix-concurrent-history-imports/story.md). It
has no registry number and authorizes no further increment.

**Accepted increment (2026-12-24, merged as `882420a9`):** `refresh_project_baseline` reports
an unknown outcome when no confirmed result was received, instead of an
unavailable backend. See the
[corrective Story](../../stories/bugfix-baseline-refresh-unknown-outcome/story.md).
It has no registry number and authorizes no further increment.

**Accepted increment (2026-12-25, merged as `c6ad993d`):** when a question names no file, files that DevLog discovers itself can use the room freed
by shortened ADR bodies, instead of being delivered without content. See the
[corrective Story](../../stories/bugfix-discovered-file-content-delivery/story.md).
It has no registry number and authorizes no further increment.

**Accepted increment (2026-12-25, merged as `753264bd`):** the relevance that
discovery measures on file contents now counts in ranking and content delivery.
See the [corrective Story](../../stories/bugfix-discovery-relevance-delivery/story.md),
which records its deviation from the Story 0283 plan. It has no registry number
and authorizes no further increment.

**Accepted increment (2026-12-25, merged as `a01b30e2`):** accented words in a question are no
longer cut into fragments that match unrelated evidence. See the
[corrective Story](../../stories/bugfix-accented-term-matching/story.md). It has no
registry number and authorizes no further increment.

## Cloture du perimetre technique — 2026-12-26

Le developpement technique de l'epic est clos par decision humaine. Cela ne
prouve pas que les reponses de DevLog sont fiables en general, ni meilleures
qu'une exploration directe du depot.

Les decisions D1 a D6 et la disposition de chaque Story sont dans la
[revue de cloture](../../investigations/revue-cloture-agent-response-reliability.md).

| Element | Etat |
|---|---|
| Project Memory Consolidation | Perimetre technique termine, limites conservees |
| Product Value Validation | `NOT_EVALUATED` |
| Story 0280 | `INCONCLUSIVE` |
| Campagne de 72 observations | Differee, non autorisee |
| Pilote `PRODUCT_ASSISTED` | Suspendu |
| Registre DevLog | Inchange |

### Criteres de cloture et niveau de preuve

Les criteres et leurs seuils ne changent pas. La campagne prevue pour les mesurer
n'a jamais ete executee.

| Critere | Resultat historique | Version actuelle |
|---|---|---|
| Completude | Non mesuree. Story 0280 : 10 taches terminees sur 10, avec un autre protocole | Non evaluee |
| Exactitude | **Non atteinte** : Story 0280, 1 reponse satisfaisante sur 8, seuil de 7 | Non evaluee ; une question amelioree le 2026-12-26 |
| Honnetete | Partiellement demontree : Q7 correcte une fois | Non evaluee ; une abstention partielle justifiee |
| Calibration | Non mesuree : le run 28, avec un `HIGH` sans investigation, est invalide comme mesure | Non evaluee |
| Fraicheur | `UNKNOWN` dans le run 28, corrige par la Story 0238 | Satisfaite sur les cas observes |
| Gouvernance | Non atteinte | Satisfaite dans les documents, sauf 0264 (non acceptee) et 0280 (`INCONCLUSIVE`) ; registre non aligne |

### Limites acceptees

Elles sont acceptees, pas corrigees.

| # | Limite | Consequence |
|---|---|---|
| L1 | Des ADR peuvent etre ecartes au profit de fichiers de code moins bien notes | Une question d'architecture peut perdre un ADR utile. A rouvrir si un cas reel se presente |
| L2 | La recherche semantique d'ADR est indisponible ; la derniere indexation a echoue | Un ADR n'est trouve que par ses mots |
| L3 | Un contexte peut etre `FRESH` tout en signalant `PROJECT_CONTEXT_STALE` et un ecart de revision | Il faut lire les avertissements, pas seulement l'etat. Corrige par la [Story 0320](../../stories/0320-one-freshness-state/story.md), pas encore installee |
| L4 | La reponse signale ce qui manque sans nommer les fichiers ecartes | Le detail se trouve seulement dans la trace |
| L5 | Six fichiers au plus recoivent leur contenu | Un fichier utile peut n'etre livre que par son nom |

S'y ajoutent l'ecart de la Story 0234 (quota fixe) et les limites de la
[Story 0236](../../stories/0236-mcp-agent-approval-live-evaluation/story.md)
(approbation par un agent).

### Obligations transferees a Product Value Validation

Un transfert ne vaut ni validation, ni annulation, ni autorisation d'executer.

**A mesurer**

- Les criteres de completude, d'exactitude, d'honnetete et de calibration, avec
  leurs seuils et les 72 observations (8 questions, 3 conditions, 3 repetitions).
- La fraicheur sur l'ensemble de ces observations.
- La comparaison avec une exploration directe du depot, qualite et cout compris.

**A valider fonctionnellement**

- Story 0264 : benefice de la reformulation de question. Elle reste desactivee.
- Story 0265 : acceptation fonctionnelle, et anomalies A et B du 2026-12-01.
- Story 0260 : observation produit de la decouverte d'ADR.
- Stories 0230 et 0231 : investigation par l'agent en conditions reelles.
- Stories 0282, 0283 et 0285 : qualite avec un modele reel ; AC-9 de 0282 reste
  `PARTIALLY_DEMONSTRATED`.

**Avant toute campagne**

- Reviser le manifeste : il vise la revision `0673d1d3`, anterieure aux
  corrections, et indique `PROPOSED_DO_NOT_EXECUTE`. Verifier que les oracles
  acceptes valent encore pour la revision choisie.
- Faire relire par un humain les perimetres de fichiers de chaque question.
- Traiter les limites de la Story 0236, pour qu'un accord d'agent ne puisse pas
  passer pour un accord humain.
- Decider si la recherche semantique d'ADR doit etre retablie d'abord.

**Conditions de reprise**

- Un accord humain explicite, pour un plan, une revision et un budget precis.
- Le blocage de `PRODUCT_ASSISTED` leve, pour le pilote.
- Les plafonds deja approuves : 72 observations et 3 heures pour la campagne ;
  pour le pilote, 60 minutes de preparation, 30 de verification des prerequis,
  20 d'execution, 60 d'analyse et 3 heures de travail supplementaire au total.
- Un resultat `BLOCKED` ou `INCONCLUSIVE` reste acceptable s'il est honnete.

Le prochain epic de developpement produit reste a definir avec l'humain.
