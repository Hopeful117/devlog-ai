# Epic — Hybrid RAG V2 : Multi-Source Engineering Knowledge Retrieval

## Statut

**PHASE 01 (EXISTING CAPABILITY ASSESSMENT) — VALIDÉE PAR LE PROPRIÉTAIRE LE 2026-12-26.**
**PHASE 02 (TARGET ARCHITECTURE) — VALIDÉE PAR LE PROPRIÉTAIRE LE 2026-12-26**
(sections 13 à 25).

L'epic a été choisi par le propriétaire du projet le 2026-12-26. Ce document
n'autorise ni implémentation, ni indexation, ni activation, ni appel fournisseur.
Verdict de la phase 01 : `READY_FOR_TARGET_ARCHITECTURE`.

- **Révision analysée :** `4c0527ec`, de contenu identique à `origin/main` (`a53625db`).
- **Méthode :** lecture du code, des tests et des documents, plus deux lectures d'état
  DevLog sans appel fournisseur. Aucune suite de tests n'a été lancée.
- **Pourquoi un nouveau document :** l'epic
  [Semantic Retrieval Provider Integration](../semantic-retrieval-provider-integration/epic.md)
  exclut explicitement les Stories, Insights et décisions. Le
  [découpage initial](../../stories/hybrid-rag-epic-breakdown.md) est un document
  historique, antérieur à l'implémentation.

## 1. Synthèse

1. **Le canal ADR est un RAG hybride complet** : inventaire à une révision fixée,
   chunks, espace vectoriel isolé, quotas, fusion, extraits et diagnostics. C'est la
   fondation à généraliser.
2. **Le canal « project-wide » (Insights, Stories, Decisions) est codé et désactivé,
   mais l'activer ne donnerait rien d'utile.** Plusieurs défauts cumulés empêchent ses
   résultats d'arriver jusqu'à l'agent (section 3). Il ne faut pas l'activer tel quel.
3. **Les Stories sont la source la moins accessible.** Une question ne voit que les
   20 Stories les plus récentes, ou la seule Story cible lorsqu'elle est fournie. Le
   dépôt en compte 290.
4. **Première extension recommandée : la découverte des documents Story**, d'abord
   lexicale et sans fournisseur, puis sémantique, sur le modèle du canal ADR.

## 2. Architecture RAG actuelle

```text
Canal ADR (opérationnel par conception, aujourd'hui sans index complet)
  Git épinglé → AdrRepositoryDocumentInventory → AdrMarkdownChunker → plan et budgets
    → file d'indexation → AI Engine /embeddings → retrieval_document_chunks (pgvector)
  Question → AdrDocumentDiscoveryIndex (lexical) ┐
           → chunks les plus proches (sémantique) ┴→ RRF 1,0 / 1,5 → DocumentBodyCollector
             → relecture du document à la révision fixée → sélection → agent

Canal project-wide (désactivé)
  Événement ou backfill → IndexableDocumentFactory → retrieval_documents (1 vecteur/doc)
  Intention → SemanticRetrievalContextCollector → fusion globale du ranker → sélection

Canal lexical des connaissances (actif dans Compose)
  Intention → tsvector sur Insights, Stories (titre seul), KnowledgeEvents
```

Propriété essentielle du canal ADR : le texte indexé n'est **jamais** une preuve. Il
sert à localiser un document, qui est ensuite relu à la révision fixée.

## 3. Capacités effectivement disponibles

| Niveau | Capacités |
|---|---|
| Opérationnelles | Recherche lexicale ADR, lecture sécurisée des documents, sélection et budgets, contrat d'embedding, suspension sur quota |
| Validées en réel, indisponibles aujourd'hui | Recherche sémantique ADR et sa fusion hybride |
| Implémentées, désactivées et non fonctionnelles de bout en bout | Indexation et recherche sémantiques des Insights, Stories et Decisions |
| Implémentées, désactivées | Compréhension de requête (Story 0264, non acceptée), capture de retrieval |
| Absentes | Découverte des documents Story par la question ; indexation des Events, Challenges, Facts, code et commits |

### État observé du canal ADR (2026-12-26)

- **Couverture `INCOMPLETE`** : l'inventaire du 2026-12-11 a échoué à la révision
  `e51a90cb` (`ADR Git object operation failed`).
- **Configuration prête** : le contrôle de préparation répond `READY` et son plan
  relit bien les 89 ADR à cette révision.
- **252 chunks sur 252 sont réutilisables, soit 0 appel fournisseur prévu.** Une
  relance ne coûterait donc aucun embedding à cette révision.
- **Une relance ne suffirait pas toujours.** L'index suit la révision ingérée
  (`e51a90cb`), alors que la dernière analyse porte sur `be39d47d`. Le canal exige une
  égalité stricte et répondrait `COVERAGE_REVISION_MISMATCH` pour cette analyse.

La cause de l'échec n'a pas été recherchée, conformément au cadre de la mission.

### Pourquoi le canal project-wide ne fonctionne pas

Ces constats viennent de la lecture du code. Ils n'ont pas été reproduits à
l'exécution.

| # | Constat | Preuve |
|---|---|---|
| P1 | La fabrique écrit les statuts `ACTIVE`, `ACCEPTED` ou `REGISTERED`/`COMPLETED`, mais la recherche exige `CURRENT` : aucun document réel ne peut sortir | [`IndexableDocumentFactory`](../../../backend/src/main/java/com/hopeful117/devlogai/retrieval/factory/IndexableDocumentFactory.java), [`RetrievalDocumentRepository`](../../../backend/src/main/java/com/hopeful117/devlogai/retrieval/repository/RetrievalDocumentRepository.java) |
| P2 | Les tests ne le voient pas : ils insèrent `CURRENT` à la main et aucun ne référence la fabrique | `RetrievalDocumentPostgresIntegrationTest`, `SemanticRetrievalContextCollectorTest` |
| P3 | Une preuve d'origine `SEMANTIC_RETRIEVAL` de type Insight, Decision ou `STORY` n'a pas de niveau de confiance reconnu et est exclue du contexte | [`TrustTierClassifier`](../../../backend/src/main/java/com/hopeful117/devlogai/engineeringcontext/mapper/TrustTierClassifier.java), `EngineeringContextContractMapper.mapEvidence` |
| P4 | Le vecteur d'une Story ne couvre que son numéro et son titre, alors qu'ADR-080 D9 prévoit objectif et critères | `IndexableDocumentFactory.fromStory` |
| P5 | La requête utilise l'objectif de l'intention, pas la question posée | `SemanticRetrievalContextCollector.buildQueryText` |
| P6 | La garde de contenu protège les ADR et les requêtes, pas les documents project-wide envoyés au fournisseur | `OutboundEmbeddingContentGuard`, utilisée par `AdrChunkPlanner` mais pas par `RetrievalDocumentIndexingServiceImpl` |
| P7 | Aucun événement n'est émis lors de l'archivage ou du remplacement d'un Insight, de la synchronisation des Stories, ni de la promotion d'une Decision proposée | `InsightServiceImpl`, `StoryCatalogSynchronizationServiceImpl`, `ProposalPromotionService` |
| P8 | Les résultats project-wide entrent dans la fusion globale et changeraient le score de toutes les preuves, code compris | `DeterministicEvidenceRanker` |
| P9 | L'activer rend la préparation ADR `BLOCKED` | contrôle `PROJECT_WIDE_SEMANTIC_DISABLED` |

P3 touche aussi le canal lexical actif : un Insight ou une Decision d'origine
`LEXICAL_SEARCH` est exclu du contexte, sauf si la copie issue du collecteur de
connaissances est conservée à la déduplication. La même copie concurrente pourrait
évincer une preuve de confiance. Cet effet n'a pas été mesuré.

Autres limites du canal lexical :

- la requête exige tous les termes de l'intention (`plainto_tsquery`), ce qui
  pénalise les formulations longues ;
- les Insights archivés ou remplacés ne sont pas filtrés ;
- l'analyse linguistique est en anglais, alors que le corpus est mixte ;
- les `KnowledgeEvent` sont présentés comme des `DECISION`, quel que soit leur type.

## 4. Matrice REUSE / ADAPT / BUILD

| Capacité | État actuel | Preuves | Classe | Travail restant | Risques |
|---|---|---|---|---|---|
| PostgreSQL et pgvector | En service, HNSW, 1 536 dimensions | V82, V83, V105 | REUSE | Aucun | Faible |
| Table de chunks | Générique dans ses colonnes, utilisée par les ADR | V105, `AdrChunkRepository` | ADAPT | Distinguer le type de corpus | Mélange de corpus |
| Couverture d'index | Une ligne par projet et dépôt, réservée aux ADR | V98, `RetrievalAdrIndexCoverage` | ADAPT | Couverture par corpus | Un échec Story bloquerait les ADR |
| Contrat `IndexableDocument` | Présent, statuts incohérents | P1, P4 | ADAPT | Statut canonique et contenu utile | Documents invisibles |
| Contrat d'embedding Core / AI Engine | En service, sans état ; 100 textes par lot au contrat, mais une requête Gemini par texte | `EmbeddingClient`, `app/api/embeddings.py`, `test_embeddings.py` | REUSE | Aucun | Faible |
| Fournisseurs d'embedding | Gemini, OpenAI et mock | `ai-engine/app/providers` | REUSE | Aucun | Conditions du Free Tier |
| Identité d'espace vectoriel | Vérifiée par Core avant tri et limite | ADR-080 D13, `VectorSpaceIdentityTest` | REUSE | Aucun | Faible |
| Quotas et suspension | Durables, sans changement de fournisseur | V103, `EmbeddingQuotaScopeServiceTest` | REUSE | Aucun | Limites réelles inconnues |
| Garde de contenu sortant | Active pour les ADR et les requêtes | `OutboundEmbeddingContentGuardTest`, P6 | ADAPT | L'appliquer à tout corpus | Fuite de données |
| Découpage Markdown | Déterministe et versionné, préfixe `ADR-NNN` | `AdrMarkdownChunkerTest`, `…CorpusTest` | ADAPT | Extraire le cœur, garder `adr-markdown-v1` identique | Invalider 252 chunks |
| Inventaire Git épinglé | Lié à `docs/decisions/ADR-*.md` | `AdrRepositoryDocumentInventoryTest` | ADAPT | Paramétrer chemin et identité | Régression ADR |
| Plan, budgets, idempotence, reprise | En service pour les ADR | `AdrChunkPlannerTest`, `ChunkedAdrIndexingPostgresIntegrationTest` | ADAPT | Étendre au corpus Story | Dépassement de plafond |
| Synchronisation des sources Git | Déclenchée à l'ingestion d'une révision | `AdrIndexingSyncListener` | ADAPT | Un corpus de plus | Révision en retard |
| Synchronisation des entités métier | Incomplète et désactivée | P7 | DEFERRED | Événements manquants | Connaissance périmée |
| Index lexical de documents | ADR seulement, en mémoire, borné | `AdrDocumentDiscoveryIndex` | ADAPT | Étendre aux Stories | Bruit de vocabulaire |
| Découverte des Stories par la question | Absente | section 5 | BUILD | Candidats Story lexicaux puis sémantiques | Éviction des ADR |
| Fusion RRF | En service, poids propres aux ADR | `RetrievalFusionServiceTest`, Stories 0273 et 0278 | REUSE | Poids à valider pour les Stories | Réglage non transférable |
| Extraits guidés par chunks | En service pour les ADR | `AdrExcerptBuilder`, Stories 0276 à 0279 | ADAPT | Accepter un autre type de document | Section utile manquée |
| Budget documentaire | 5 documents, 4 000 caractères chacun, 12 000 au total | `DocumentBudgetPolicy` | ADAPT | Répartition entre types, plafonds constants | Concurrence ADR / Story |
| Isolation, confiance, traçabilité | En service pour ADR et `STORY_DOCUMENT` | `TrustTierClassifier`, `AdrDiscoveryTrace` | REUSE | Étendre la trace aux Stories | Faible |
| Statut et applicabilité | Lu pour les ADR ; absent des Decisions ; à deux sources pour les Stories | `AdrStatusParser`, `StoryStatus` | ADAPT | Règle d'affichage pour les Stories | Story historique prise pour l'état actuel |
| Canal project-wide | Désactivé, non fonctionnel | P1 à P9 | DEFERRED | Réparer avant toute activation | Résultat vide ou nuisible |
| Harnais d'évaluation du retrieval | Jeux ADR gelés et de contrôle | `ai-engine/evaluations/adr_retrieval.py` | ADAPT | Jeu de questions Story | Sur-ajustement |
| Volumes d'Insights, Decisions, Events, Challenges | Non mesurés | — | UNKNOWN | Un comptage en lecture | Priorités à réviser |

## 5. Éligibilité des sources

| Source | Valeur | Maturité | Autorité | Volume et coût | Fraîcheur et duplication | Effort | Priorité |
|---|---|---|---|---|---|---|---|
| ADR | Forte | Élevée | Déclarative humaine | 89 documents, 252 chunks indexés | Révision stricte | Aucun, hors remise en service | Socle |
| **Engineering Stories** | **Forte** | Moyenne : lecture et confiance prêtes, découverte absente | Déclarative humaine, jamais preuve d'implémentation | 290 documents, 2,6 Mo, 659 chunks pour le texte entier (mesure de la phase 02) | Statut à deux sources ; répète parfois les ADR | Moyen | **1** |
| Insights validés | Moyenne | Faible (P1, P3, P7) | `TRUSTED` | Non mesuré | Remplacement non propagé | Moyen | 2 |
| Engineering Decisions | Moyenne | Faible | `TRUSTED` | Non mesuré ; 20 plus récentes visibles | Aucun statut d'applicabilité ; recoupe les ADR | Moyen | 3 |
| Engineering Events | Moyenne pour l'historique | Candidats seulement, 20 maximum | `TRUSTED` | Non mesuré | Immuables, donc historiques | Moyen | 4 |
| Challenges | Faible à moyenne | Ouverts seulement, 20 maximum | Déclarative humaine | Non mesuré | Statut changeant | Faible | Différée |
| Facts et Observations | Faible en sémantique | Recherche par ancrage historique | Technique | Plus de 44 000 selon ADR-080 | Forte répétition entre analyses | Élevé | Différée |
| Code source | Forte, déjà servie | Élevée : découverte par la question (Story 0283) | Technique | Volumineux, change à chaque commit | Très élevée | Élevé | Différée |
| Commits et diffs | Faible marginalement | Recherche par mots-clés et diffs ciblés | Technique | Élevé | Immuables | Élevé | Différée |

Le volume Story a été mesuré en phase 02 et remplace l'estimation initiale de 370 à
610 chunks, calculée sur la seule taille des fichiers.

### Pourquoi les Stories sont difficiles à atteindre aujourd'hui

- [`ProjectContextProviderImpl`](../../../backend/src/main/java/com/hopeful117/devlogai/projectcontext/ProjectContextProviderImpl.java)
  limite les candidats aux 20 Stories les plus récemment créées, soit environ 7 % du
  corpus actuel.
- Quand une Story cible est fournie, `RepositoryContextAdapter` ne garde qu'elle.
- La découverte de fichiers ignore les fichiers Markdown, sauf s'ils sont demandés.
- La recherche plein texte ne porte que sur le titre.

Les seules autres voies sont une référence depuis la Story cible ou un fichier demandé
explicitement.

## 6. Principaux écarts fonctionnels

1. Une question sur l'historique ou l'intention d'une fonctionnalité ne retrouve pas
   la Story concernée si elle est ancienne.
2. Le canal sémantique dépend d'une égalité stricte entre révision analysée et révision
   indexée. Tout corpus supplémentaire hériterait de cette fragilité.
3. Les ADR et les Stories se partageront un budget déjà saturé : l'observation du
   26 décembre montrait 3 ADR écartés, hors sujet dans ce cas *(corrigé en phase 02 : la
   première version les disait utiles)*.
4. Le cycle de vie des Insights et des Decisions n'atteint pas l'index.
5. Un canal désactivé paraît prêt alors qu'il ne l'est pas.

## 7. Première extension recommandée

> **Affiné en phase 02 :** 659 appels au lieu de 370 à 610 estimés, et document entier plutôt
> que sections choisies. Voir les sections 16, 20 et 23.

**Découvrir les documents Story à partir de la question, sur le modèle du canal ADR.**

Pourquoi les Stories avant les Insights : les Insights actifs sont déjà tous candidats,
leur difficulté est donc le classement. La plupart des Stories ne sont même pas
candidates. Le gain attendu porte sur le rappel, là où la recherche sémantique est la
plus utile. L'infrastructure ADR s'y applique aussi directement, puisqu'il s'agit de
Markdown versionné dans Git.

| Incrément | Contenu | Fournisseur |
|---|---|---|
| **A — Lexical** | Index borné des documents Story, candidats `STORY_DOCUMENT` relus à la révision fixée, statut du registre affiché, répartition du budget avec les ADR | Aucun |
| **B — Sémantique** | Découpage, couverture séparée, indexation, fusion avec A | 659 appels pour la première indexation, à autoriser séparément |

A apporte une valeur seul, fonctionne sans fournisseur et sert de référence pour
juger B. **Si B n'améliore pas nettement A sur un jeu de questions figé à l'avance, il
ne doit pas être activé.** L'expérience ADR justifie ce contrôle : au premier essai
(Story 0272), l'hybride faisait moins bien que le lexical seul (0,29 contre 0,38).

Le plafond actuel est de 400 chunks et 400 appels par génération. L'indexation des
Stories le dépasse (section 20).

**Hors périmètre de la première version :** Insights, Decisions, Events, Challenges,
Facts, code, commits, reclassement par LLM, compréhension de requête et activation du
canal project-wide.

## 8. Roadmap minimale

| Étape | Contenu | Dépend de | Effort |
|---|---|---|---|
| 01 — Assessment | Ce document | — | Fait |
| 02 — Target Architecture | Décisions D1 à D7 et amendement d'ADR-080 | Validation de 01 | S |
| 03 — Découverte lexicale des Stories | Incrément A, avec jeu de questions figé et mesure du retrieval | 02 | M |
| 04 — Hybride des Stories | Incrément B, fraîcheur et invalidation comprises | 03, canal ADR rétabli, autorisation d'envoi | L |
| 05 — Validation fonctionnelle | Décision d'activer ou non B | 04 | S à M |
| 06 — Source suivante | Insights ou Decisions, après réparation de P1 à P8 | 05 et mesure des volumes | M |

Changements par rapport à la séquence initiale :

- *Multi-Source Indexing* et *Hybrid Retrieval Integration* fusionnent dans des
  tranches livrables par source.
- *Knowledge Lifecycle* n'est plus une phase : chaque source doit gérer sa fraîcheur et
  son invalidation avant d'être activée.
- La mesure du retrieval commence dès l'étape 03. Elle est déterministe et distincte
  de la campagne Product Value Validation, qui reste suspendue.

La remise en service du canal ADR est indépendante des étapes 02 et 03. Elle relève
d'une opération autorisée séparément et devient nécessaire à l'étape 04.

## 9. Décisions architecturales nécessaires

> **Traitées en phase 02.** La numérotation D1 à D7 ci-dessous est celle de la phase 01 ; les
> décisions en vigueur sont D15 à D20, en section 24.

| # | Question | Recommandation |
|---|---|---|
| D1 | Généraliser le canal ADR ou réparer le canal project-wide ? | Généraliser pour les documents Git ; garder l'autre désactivé jusqu'à l'étape 06 |
| D2 | Couverture commune ou par corpus ? | Par corpus, pour qu'un échec Story n'affecte jamais les ADR |
| D3 | Exiger la même révision ou accepter un contenu identique ? | Étudier l'acceptation d'un document dont l'empreinte est identique à la révision analysée |
| D4 | Comment partager les 5 documents et 12 000 caractères ? | Garder les plafonds et garantir une place aux ADR pertinents |
| D5 | Quel statut présenter pour une Story ? | Statut du registre et statut du document affichés séparément, sans en déduire que le code est présent |
| D6 | Texte entier ou sections utiles ? | ~~Sections utiles~~ Texte entier, après mesure (section 16), avec un découpage versionné propre aux Stories |
| D7 | Envoyer le texte des Stories au fournisseur d'embeddings ? | Décision humaine distincte : l'autorisation existante ne couvre que les ADR |

ADR-080 devra être amendé : D14 ne couvre que les ADR. Deux écarts sont aussi à
réconcilier : D9 (contenu indexé des Stories) et D11 (les documents remplacés devaient
rester consultables, mais la recherche les exclut).

## 10. Risques

| Risque | Niveau | Réponse |
|---|---|---|
| Les Stories évincent des ADR ou du code utiles | Élevé | D4, mesure de non-régression ADR à chaque étape |
| Une Story ancienne est lue comme l'état actuel du système | Élevé | D5, niveau `HUMAN_AUTHORED` conservé |
| Régression du canal ADR pendant la généralisation | Moyen | `adr-markdown-v1` inchangé, réutilisation des chunks vérifiée |
| Index indisponible ou en retard sur la révision | Moyen | Incrément A autonome, D3 |
| Contenu sensible envoyé au fournisseur | Moyen | D7 et garde de contenu ; un contrôle approché des 290 Stories n'a rien signalé |
| Quota gratuit insuffisant | Inconnu | Limites non affichées par le fournisseur au 2026-12-01 ; plan chiffré avant indexation |

## 11. Zones non vérifiées

- Volumes d'Insights, Decisions, Events et Challenges.
- Comportement à l'exécution des défauts P1 à P9.
- Cause de l'échec d'indexation ADR.
- Gain réel de la recherche sémantique sur les Stories : aucune mesure n'existe.
- Couverture de tests : présence et objet constatés, exécution non relancée.
- Les Stories 0200 à 0206 affichent toujours `DESIGN APPROVED` alors que leur code est
  intégré ; leur acceptation n'est pas établie ici.

## 12. Obligations à garder visibles

- La divergence entre [ADR-083](../../decisions/ADR-083.md) et la Story 0236 doit être
  traitée avant toute campagne d'évaluation concernée.
- Product Value Validation reste `NOT_EVALUATED` et suspendue.
- Les limites acceptées d'[Agent Response Reliability](../agent-response-reliability/epic.md)
  restent en vigueur.

# Partie II — Architecture cible (Phase 02)

**Statut : VALIDÉE PAR LE PROPRIÉTAIRE LE 2026-12-26** (D15 à D20 et seuils). Conception
seulement : aucun code, aucune indexation, aucun appel fournisseur. Les décisions
durables sont acceptées dans l'[amendement D15–D20 d'ADR-080](../../decisions/ADR-080.md#amendment--d15d20-repository-document-corpora-and-story-retrieval-2026-12-26-hybrid-rag-v2).

## 13. Vue d'ensemble

```text
                     Git épinglé à la révision analysée
                                  │
                 Descripteur de corpus (ADR | ENGINEERING_STORY)
              ┌───────────────────┴────────────────────┐
   Index lexical en mémoire                Index sémantique (incrément B)
   par projet, source, révision            chunks + couverture par corpus
              └───────────────────┬────────────────────┘
                 Question → candidats → fusion RRF PAR corpus
                                  │
      Admission commune : 5 documents, 12 000 caractères, places réservées
                                  │
   Relecture sécurisée du document + statut du registre → extrait → preuve
                                  │
              Classement, sélection et livraison existants → agent
```

Trois règles structurent l'ensemble :

1. **L'index localise, Git prouve.** Le contenu livré est toujours relu à la révision
   analysée.
2. **On ne compare jamais les scores de deux corpus.** Chaque corpus est classé seul ;
   la concurrence se règle par des places.
3. **L'état métier n'est jamais un filtre d'index.** Il est lu au moment de livrer.

### Responsabilités

| Composant | Responsabilité |
|---|---|
| Java Core | Autorisation, inventaire, découpage, couverture, recherche, fusion, budgets, statut, confiance, provenance |
| AI Engine | Transformer un texte autorisé en vecteur, sans état ni accès au dépôt |
| PostgreSQL | Projection reconstructible, jamais source de vérité |
| MCP / REST | Transport ; aucun nouvel outil nécessaire |

## 14. Modèle de sources

Un **descripteur de corpus** remplace les constantes propres aux ADR. Il ne couvre que
les documents Markdown versionnés dans Git.

| Champ | ADR | Engineering Story |
|---|---|---|
| Corpus | `ADR` | `ENGINEERING_STORY` |
| Chemin éligible | `docs/decisions/ADR-NNN.md` | `docs/stories/NNNN-*/story.md` |
| Identité canonique | projet + source + chemin | projet + source + chemin |
| Autorité du contenu | Git, à la révision analysée | Git, à la révision analysée |
| Autorité du statut | Document | Registre DevLog, plus le texte du document |
| Type de preuve | `ADR_DOCUMENT` | `STORY_DOCUMENT` |
| Confiance | `HUMAN_AUTHORED` | `HUMAN_AUTHORED` |
| Découpage | `adr-markdown-v1`, inchangé | `story-markdown-v1` |
| Plafonds d'indexation | 400 chunks, 400 appels | Propres au corpus (section 20) |
| Activation | Drapeaux existants | Drapeaux propres, désactivés par défaut |

**Insights, Decisions et Events ne rentrent pas dans ce descripteur.** Ce sont des
entités de base de données : leur version est un identifiant plus une empreinte de
contenu, pas une révision Git. Ils réutiliseront plus tard le contrat de candidat, la
fusion, l'espace vectoriel, les quotas et la garde de contenu, avec leur propre
famille de sources. Cette famille n'est pas conçue ici.

## 15. État métier et état d'indexation

| Dimension | Valeurs | Autorité | Usage |
|---|---|---|---|
| **État métier** | `REGISTERED`, `IN_PROGRESS`, `COMPLETED`, `ACTIVE`, `SUPERSEDED`… | Registre ou document | Lu à la livraison et affiché ; ne filtre jamais l'index |
| **Validité de la représentation** | Appartenance à une génération complète, dans le bon espace vectoriel, avec un contenu identique | Core, calculée | Seul filtre technique |

- La colonne `retrieval_documents.status` garde la valeur `CURRENT` et ne signifie plus
  que « représentation valide ». Aucun statut métier n'y est écrit.
- Un changement de statut dans le registre ne provoque aucune réindexation.
- Une Story `COMPLETED` est donc trouvable, et présentée comme un élément historique.

Le défaut P1 du canal project-wide est ainsi évité par conception. Ce canal reste
désactivé et n'est pas réparé dans cet epic.

## 16. Contrat Engineering Story

### Contenu retenu

- **Indexé :** le `story.md` numéroté, en entier. Objectif, contexte, critères,
  décisions et limites y sont déjà.
- **Lu dans le registre à la livraison :** identifiant, numéro, statut, commits de base
  et cible.
- **Exclus :** les 958 autres fichiers Markdown des dossiers Story (6,7 Mo de plans et
  rapports), et les 14 `story.md` non numérotés, que le registre ignore déjà.

La phase 01 suggérait de n'indexer que des sections choisies. **La mesure l'infirme** :
filtrer produit 883 chunks au lieu de 659, car les sections restantes ne se regroupent
plus.

### Lien entre registre et document

| Situation | Traitement |
|---|---|
| Même chemin | Lien établi |
| Même numéro, chemin différent | Lien établi, divergence `REGISTRY_PATH_MISMATCH` signalée |
| Document sans entrée au registre | Éligible, statut `UNREGISTERED` |
| Entrée sans document à cette révision | Pas de candidat documentaire ; la preuve structurée actuelle reste possible |
| Statuts différents | Les deux sont livrés ; le texte ne remplace jamais le registre (Story 0287) |

### Ce qu'une Story livrée affirme, et n'affirme pas

| Information | Présentation |
|---|---|
| Statut canonique | Valeur du registre, avec son origine |
| Contenu documentaire | Extrait, chemin, révision et plages exactes |
| Acceptation humaine | Section de statut citée telle quelle, jamais convertie en verdict |
| Preuve technique | `implementationEvidence=NOT_ESTABLISHED` |
| Applicabilité actuelle | `applicability=NOT_ESTABLISHED` : à confirmer par le code ou un ADR |

La confiance reste `HUMAN_AUTHORED`, quels que soient le rang ou la similarité. La
preuve structurée `ENGINEERING_STORY` et le document `STORY_DOCUMENT` gardent des
références distinctes ; le second porte l'identifiant de la première.

## 17. Découverte, fusion et livraison

1. **Atteindre une Story ancienne.** L'index est construit sur l'inventaire Git complet,
   pas sur la liste des 20 Stories récentes. Fournir une Story cible n'empêche plus d'en
   découvrir d'autres ; la cible est exclue de la découverte.
2. **Dépasser le titre.** L'index lexical porte sur tout le document. Le meilleur passage
   est choisi parmi les chunks déterministes.
3. **Canaux.** Structuré : Story cible et Stories qu'elle cite, comportement inchangé.
   Lexical : au moins la moitié des termes de la question, règle déjà utilisée pour les
   ADR. Sémantique : incrément B.
4. **Fusion.** RRF au sein du corpus, avec les paramètres ADR validés comme point de
   départ. Ils ne sont pas réajustés sans mesure.
5. **Déduplication.** Par source, chemin et révision ; les canaux d'origine sont
   conservés.
6. **Extrait.** En-tête de statut puis meilleurs passages, avec plages exactes. Le
   constructeur ADR ne reconnaît que « Status » : il devra aussi lire « Statut »,
   utilisé par 35 Stories.

Le mode documentaire strict (ADR-088) peut utiliser le canal lexical. Le canal
sémantique y reste exclu.

## 18. Indexation et couverture

### Contrat

Une couverture existe par **projet, source et corpus**. Elle enregistre la révision
cible, l'empreinte du corpus, la version de découpage, l'espace vectoriel, les nombres
attendus et indexés, et l'état.

**Empreinte du corpus :** hachage de la liste ordonnée des chemins éligibles et de leurs
identifiants d'objets Git. Elle se calcule sans lire les documents.

### Révision équivalente

Aujourd'hui, l'index n'est utilisable que si la révision analysée est exactement celle
de l'index. Décision D18 : l'accepter aussi quand **l'empreinte du corpus est identique
aux deux révisions**.

La garantie ne faiblit pas : elle reste « le contenu indexé est celui de la révision
analysée », prouvée par le contenu au lieu du numéro de commit. Toute différence, même
d'un seul document, conserve `COVERAGE_REVISION_MISMATCH`. Les empreintes de chunks sont
toujours vérifiées à la livraison. La requête SQL actuelle exige aussi que la révision
importée soit celle de l'index : cette condition doit suivre la même règle.

Sur les 59 dernières fusions dans `main`, 48 n'ont changé aucune Story et 49 aucun ADR.

### Générations

- **Active et candidate.** Une nouvelle génération se construit à côté de l'active et la
  remplace seulement une fois complète. Aujourd'hui, l'unique ligne de couverture est
  réécrite dès le lancement : un échec retire donc aussi la génération précédente. Garder
  l'active ne sert que les révisions au contenu identique ; si le corpus a changé, le canal
  sémantique reste omis jusqu'à la fin de la nouvelle indexation.
- **Lignes parentes.** Un document n'a aujourd'hui qu'une ligne, rattachée à une seule
  génération. S2 doit permettre à deux générations de coexister sans que la candidate
  modifie l'active.
- **Exhaustivité.** Une génération partielle n'est jamais interrogée.
- **Suppression.** Un document absent du nouvel inventaire disparaît à l'activation.
- **Réutilisation.** Un chunk identique reprend son vecteur sans appel, comme pour les
  ADR.

### Défaut à corriger avant tout partage de la table

`AdrChunkRepository.deleteOutsideGeneration` supprime **tous** les chunks du dépôt qui
n'appartiennent pas à la génération terminée. Avec deux corpus, terminer l'index ADR
effacerait l'index Story, et inversement. La table des chunks doit porter le corpus et
la purge s'y limiter.

## 19. Composition, budgets et sécurité

### Places

Les plafonds ne changent pas : 5 documents, 4 000 caractères par document, 12 000 au
total, puis les limites de sélection existantes. Dans l'ordre actuel, tous les ADR
passent avant les Stories ; sans règle, elles ne seraient presque jamais admises.

| Requête | Story cible | ADR prioritaires | Stories découvertes |
|---|---|---|---|
| Question seule | — | 3 places réservées | 2 au maximum |
| Question avec Story cible | 1 | 3 places réservées | 1 au maximum |

- Une place non utilisée revient au corpus suivant, sans dépasser le maximum Story.
- **Aucune place n'est remplie par défaut** : sans Story éligible, les ADR gardent tout.
- Les Stories citées par la Story cible gardent leur comportement actuel.
- Les fichiers explicitement demandés gardent leur priorité.
- Dans le pire cas, les 4e et 5e ADR cèdent leur place. Cet effet est mesuré.

La sélection finale réutilise ses pondérations. Le score documentaire d'une Story y est
transmis comme celui d'un ADR ; les tests doivent montrer qu'aucun ADR utile n'est évincé
à cette étape.

### Diagnostics

- `STORY_LEXICAL_DISCOVERY_OMITTED:<raison>` et `STORY_SEMANTIC_DISCOVERY_OMITTED:<raison>`,
  avec les raisons existantes.
- La trace indique candidats, canaux, rangs et motif d'admission, dont
  `CORPUS_SLOT_LIMIT`. Elle ne contient aucun texte.
- L'absence de Story trouvée n'est jamais présentée comme une preuve d'absence.

### Parcours de sécurité

| Étape | Garantie |
|---|---|
| Accès | Projet autorisé et source active vérifiés avant l'inventaire |
| Lecture | Objets Git réguliers, chemins du corpus uniquement, limites de taille |
| Envoi | Drapeau du corpus, **autorisation humaine propre aux Stories**, garde de contenu sur chaque chunk |
| Recherche | Filtres projet, source, corpus, génération et espace vectoriel avant le tri |
| Livraison | Relecture, provenance et confiance calculées par Core |
| Panne ou quota | Canal lexical conservé, omission signalée, aucun autre fournisseur |

Les propositions non validées ne sont pas des documents du corpus et n'y entrent jamais.
La question est convertie en vecteur **une seule fois** et sert aux deux corpus.

## 20. Coûts et faisabilité

Mesures faites sur `4c0527ec` avec un portage du découpeur ADR. Appliqué aux ADR de
`e51a90cb`, il redonne exactement les 252 chunks du plan réel.

| Élément | Valeur | Nature |
|---|---|---|
| Stories numérotées, toutes éligibles | 290 | Mesuré |
| Chunks et vecteurs nécessaires | **659** | Mesuré, à confirmer avec `story-markdown-v1` |
| Maximum par document | 13 | Mesuré |
| Stories tenant en un seul chunk | 120 | Mesuré |
| Requêtes fournisseur | **659** | L'adaptateur Gemini envoie un texte par requête |
| Vecteurs réutilisables au départ | 0 | Aucun index Story |
| Volume à convertir | environ 670 000 tokens | Estimé à 4 octets par token |
| Durée minimale | environ 23 minutes | Limite observée de 30 000 tokens par minute |
| Coût, palier gratuit | 0 | Tarif public |
| Coût si payant (non autorisé) | environ 0,13 $ | 0,20 $ par million de tokens |
| Coût incrémental | 73 chunks sur 59 fusions, dont 54 pour la seule clôture ARR | Mesuré |
| Coût par question | 1 vecteur, déjà payé par le canal ADR | Conception |
| Stockage | environ 10 à 15 Mo par génération, le double pendant une bascule | Estimé |

- **L'estimation de 370 à 610 appels est remplacée par 659.**
- **Le plafond actuel de 400 chunks et 400 appels refuserait cette indexation.** Le
  corpus Story a besoin de ses propres plafonds ; 800 et 800 sont retenus. Ce sont des
  garde-fous d'indexation, pas des budgets de contexte.
- Le regroupement de textes chez le fournisseur réduirait les requêtes, pas les tokens,
  qui sont la vraie limite. Il n'est pas proposé.
- L'indexation sera interrompue par des suspensions de quota. Le mécanisme existant
  reprend seul, comme lors de l'indexation ADR.
- Au palier gratuit, le fournisseur **peut utiliser les contenus pour améliorer ses
  produits**. Les 9 motifs de la garde n'ont rien signalé sur les 659 chunks ; ce n'est
  pas une garantie de confidentialité.

Incertitudes : quota journalier inconnu, nombre réel de tokens, tarifs susceptibles de
changer. Tarifs consultés le 2026-12-26 dans la
[documentation publique](https://aistudio.google.com/docs/pricing).

## 21. Stratégie de livraison

### Sondage de faisabilité

Sept questions ont été simulées avec l'algorithme lexical ADR appliqué aux Stories. Elles
sont trop peu nombreuses et ont été écrites par l'agent : ce n'est pas une évaluation.

| Question | Rang de la Story attendue |
|---|---|
| Vocabulaire de la Story (0267) | 1 |
| Règle d'autorité entre registre et fichier (0287) | 7 |
| Paraphrase sur les quotas (0267) | 40 |
| Question en français, Story en anglais (0268) | 114 |

Le lexical suffit quand le vocabulaire coïncide et échoue sinon. **Cela confirme B comme
objectif principal** et déconseille d'optimiser longuement A.

### Passage de A à B

La construction de B démarre lorsque :

1. A est accepté et ne dégrade pas la recherche ADR ;
2. la mesure de A confirme un manque sur les paraphrases (rappel livré inférieur à 0,80) ;
3. les décisions d'architecture correspondantes sont validées.

Si A dépasse 0,80, la poursuite devient une décision humaine. L'**envoi** des Stories au
fournisseur exige en plus son autorisation propre.

## 22. Validation fonctionnelle

**Trois conditions** comparées sur le même jeu : comportement actuel, lexical étendu,
hybride. La mesure porte sur les documents trouvés et livrés, sans génération par LLM.

**Jeu figé avant toute mesure et validé par l'humain :** 24 questions, plus 8 de contrôle
jamais utilisées pour régler le système.

| Catégorie | Jeu | Contrôle |
|---|---|---|
| Story ancienne, vocabulaire proche | 6 | 2 |
| Paraphrase, dont questions en français | 8 | 3 |
| Stories aux sujets proches | 3 | 1 |
| Story historique potentiellement obsolète | 2 | — |
| Concurrence Story / ADR | 2 | 1 |
| Aucune preuve pertinente | 3 | 1 |

La source non autorisée et la panne du fournisseur sont vérifiées par des tests
automatisés. Les jeux ADR existants servent de contrôle de non-régression.

| Mesure | Seuil pour A | Seuil pour activer B |
|---|---|---|
| Story attendue livrée, vocabulaire proche | ≥ 0,80 | Pas plus d'une question perdue face à A |
| Story attendue livrée, paraphrases | Mesuré, sans seuil | Au moins +0,20 face à A, confirmé sur le contrôle |
| Passage utile présent dans l'extrait | Mesuré | Pas inférieur à A |
| Stories livrées sans preuve pertinente | 2 au plus par question | Pas supérieur à A |
| ADR attendus livrés | Au plus une question perdue sur le jeu ADR | Idem |
| Plafonds, provenance, isolation | 100 % | 100 % |
| Appels fournisseur | 0 | 1 par question au plus |
| Latence ajoutée, index chaud (p95) | ≤ 150 ms | ≤ 150 ms hors vectorisation déjà payée |

Le coût de mesure de B est d'une centaine de vecteurs de questions au plus. Ce protocole
ne relance pas Product Value Validation et ne permet aucune conclusion sur la qualité
générale des réponses.

## 23. Plan d'implémentation

Quatre Stories. S1 porte le numéro 0311, S2 le numéro 0312, S3 le numéro 0313 et S4 le numéro 0314.

### S1 — Découverte lexicale des Engineering Stories (incrément A)

> Conception validée et implémentation autorisée le 2026-12-26 : [Story 0311](../../stories/0311-question-driven-story-lexical-discovery/story.md).
>
> **Acceptée par le propriétaire du projet le 2026-12-26** ([PR 490](https://github.com/Hopeful117/devlog-ai/pull/490)),
> non déployée et désactivée par défaut. Vocabulaire proche : 6/6. Paraphrases : 1/8. Maximum par défaut ramené à une Story, car
> deux font perdre trois questions ADR. Détails : [rapport](../../stories/0311-question-driven-story-lexical-discovery/implementation-report.md).

- **Objectif :** retrouver une Story pertinente parmi toutes celles du dépôt, sans
  fournisseur.
- **Périmètre :** descripteur de corpus, index lexical Story, passages, lien au registre,
  places réservées, diagnostics, jeu de questions figé et mesure.
- **Réutilise :** `AdrDocumentDiscoveryIndex`, `DocumentBodyCollector`,
  `SecureRepositoryContentReader`, extraits, trace, harnais d'évaluation.
- **Travail réel :** généraliser l'index et l'extrait, écrire `story-markdown-v1` et la
  règle de places.
- **Dépendances :** D15, D16 et D19 acceptées.
- **Critères d'acceptation :** une Story hors des 20 récentes est livrée avec chemin,
  révision, plages et statut du registre ; les cinq situations de la section 16 sont
  couvertes ; seuils de A atteints ; aucun appel fournisseur ; mode strict respecté ;
  comportement inchangé lorsque le drapeau est désactivé.
- **Tests :** unitaires (index, lien, places, extrait), intégration Core jusqu'au
  contexte, isolation entre projets, non-régression ADR.
- **Effort :** M à L. **Risque :** bruit lexical et éviction d'ADR.

### S2 — Index documentaire par corpus

> Conception validée par le propriétaire le 2026-12-26 : [Story 0312](../../stories/0312-corpus-scoped-document-index/story.md).
> Implémentée, fusionnée et **acceptée** le même jour, sans déploiement ni indexation. Détails :
> [rapport](../../stories/0312-corpus-scoped-document-index/implementation-report.md).

- **Objectif :** rendre l'index sûr pour plusieurs corpus et plus disponible, à
  comportement ADR égal.
- **Périmètre :** migration du schéma, purge limitée au corpus, générations active et
  candidate, empreinte et révision équivalente, inventaire et découpage paramétrés,
  état et préparation par corpus.
- **Réutilise :** file d'indexation, plan, budgets, quotas, espace vectoriel.
- **Travail réel :** couverture, cycle des générations, lignes parentes et condition SQL de
  révision ; le reste est du paramétrage.
- **Dépendances :** D17 et D18 acceptées. Peut suivre S1 ou avancer en parallèle, hors
  découpeur commun.
- **Critères d'acceptation :** les empreintes des 252 chunks ADR sont inchangées ;
  terminer un corpus ne modifie pas l'autre ; un échec conserve la génération active ;
  un contenu identique est accepté à une autre révision, un contenu différent refusé ;
  aucun appel fournisseur.
- **Tests :** migration et cycle complet sur PostgreSQL, concurrence, reprise, corpus
  croisés.
- **Effort :** L. **Risque :** régression du canal ADR.

### S3 — Recherche hybride des Engineering Stories (incrément B, code)

> Conception validée par le propriétaire le 2026-12-26, implémentée, fusionnée ([PR 492](https://github.com/Hopeful117/devlog-ai/pull/492))
> et acceptée le même jour : [Story 0313](../../stories/0313-story-hybrid-retrieval/story.md),
> [rapport](../../stories/0313-story-hybrid-retrieval/implementation-report.md). Non déployée ; aucune Story indexée ni envoyée.

- **Objectif :** ajouter le canal sémantique et sa fusion, désactivés par défaut.
- **Périmètre :** indexation Story, recherche, vecteur de question partagé, fusion,
  extraits, invalidation, drapeaux et contrôle de préparation propres au corpus.
- **Réutilise :** S1, S2, contrat d'embedding, RRF, garde de contenu.
- **Travail réel :** branchement du corpus et partage du vecteur de question.
- **Dépendances :** S1, S2 et D20 acceptées.
- **Critères d'acceptation :** parcours complet avec un fournisseur simulé ; panne et
  quota laissent le résultat lexical identique à A ; espaces et projets isolés ; garde
  bloquante ; un seul vecteur par question ; rien ne part tant que le drapeau est
  désactivé.
- **Tests :** intégration PostgreSQL avec vecteurs simulés, pannes, isolation.
- **Effort :** M. **Risque :** paramètres ADR mal adaptés aux Stories.

### S4 — Activation contrôlée et validation fonctionnelle

> Conception validée par le propriétaire le 2026-12-26 : [Story 0314](../../stories/0314-story-retrieval-measurement-and-activation/story.md).
>
> **Mesurée en local le 2026-12-27. Verdict : ne pas activer la recherche sémantique.** Paraphrases : 1/8 → 5/8,
> mais une Story est livrée pour chacune des questions sans réponse (1/3 → 3/3). Installation inchangée.
> **Acceptée par le propriétaire le 2026-12-27 : rien n'est activé.** Détails : [rapport](../../stories/0314-story-retrieval-measurement-and-activation/measurement-report.md).
>
> **Suite :** [Story 0315](../../stories/0315-story-discovery-abstention/story.md), répondre « aucune Story pertinente ».
> **Mesurée en local le 2026-12-28. Verdict : ne pas activer.** Stories livrées sans réponse : 12/20 → 5/20 (4 au plus
> exigées) ; latence 163 ms (150 au plus). **Acceptée par le propriétaire le 2026-12-28 : rien n'est activé.** Détails : [rapport](../../stories/0315-story-discovery-abstention/measurement-report.md).

- **Objectif :** indexer les Stories et décider, sur preuve, d'activer ou non B.
- **Périmètre :** autorisation d'envoi, plan chiffré, indexation, mesure des trois
  conditions, décision.
- **Réutilise :** procédure de la Story 0270, harnais des Stories 0272 à 0279.
- **Dépendances :** S3 et autorisation humaine distincte ; canal ADR rétabli pour mesurer
  la concurrence hybride.
- **Critères d'acceptation :** couverture complète ; seuils de B appliqués tels quels ;
  verdict publié même défavorable ; retour à A vérifié par le drapeau.
- **Tests :** rejeu des jeux figés, essai de désactivation.
- **Effort :** M. **Risque :** quota et gain insuffisant.

## 24. Décisions validées

Validées par le propriétaire le 2026-12-26, avec les seuils de la section 22. Cette
validation n'autorise ni l'implémentation de S1 à S4, ni l'indexation, ni l'activation.
Le jeu de questions a été validé le même jour, avec la Story 0311.

| # | Décision | Pourquoi elle est nécessaire |
|---|---|---|
| **D15** | Autoriser la découverte de Stories par la question, sans relation préalable | **Contredit des ADR acceptés** : ADR-063 §42.5 et §42.8, ADR-085 (ADR seulement), ADR-086 (chemin demandé ou relation exigés) |
| D16 | Séparer état métier et validité de l'index ; contrat Story | Fixe ce qu'une Story livrée affirme |
| D17 | Couverture et purge par corpus, générations active et candidate | Modifie le schéma et corrige la purge |
| D18 | Accepter une révision au contenu identique | Modifie une garantie existante, y compris pour les ADR |
| D19 | Réserver 3 places aux ADR et au plus 2 aux Stories découvertes | Nouvelle règle d'admission, à budget constant |
| D20 | Indexer le `story.md` entier, avec des plafonds propres (800 / 800) | Dépasse les plafonds ADR actuels |

L'autorisation d'envoyer les Stories au fournisseur reste **distincte** et n'est demandée
qu'avant S4.

## 25. Risques et limites de la conception

- **Bruit lexical.** Une question sans rapport a tout de même 6 Stories au-dessus du seuil
  de termes dans le sondage. Le maximum de 2 places limite l'effet sans l'annuler.
- **Story lue comme l'état actuel.** Les marqueurs réduisent ce risque, mais le modèle peut
  les ignorer. Aucun test d'interprétation par LLM n'est prévu ici.
- **Régression ADR en S2.** C'est le risque technique principal.
- **Seuils validés, mais fixés par jugement.** Ils ne reposent sur aucune mesure préalable et
  ne doivent pas être ajustés après les résultats.
- **Portage du découpeur.** Seul le nombre de chunks ADR a été confirmé ; le résultat Story
  dépendra de `story-markdown-v1`.
- **Obligations inchangées :** section 12, dont ADR-083 / Story 0236 et Product Value
  Validation.

## Références

- [ADR-080 — Hybrid Retrieval Architecture](../../decisions/ADR-080.md)
- [ADR-063](../../decisions/ADR-063.md), [ADR-085](../../decisions/ADR-085.md),
  [ADR-086](../../decisions/ADR-086.md) et [ADR-088](../../decisions/ADR-088.md)
- [Story 0287 — intégrité documentaire](../../stories/0287-documentary-evidence-integrity/story.md)
- [Story 0269 — découpage et indexation contrôlée](../../stories/0269-deterministic-adr-chunking-controlled-indexing/story.md)
- [Story 0270 — activation contrôlée](../../stories/0270-controlled-free-tier-activation-adr-indexing/story.md)
- [Rapport d'évaluation 0272](../../evaluation/story-0272-adr-hybrid-retrieval-report.md)
- [Revue de clôture ARR](../../investigations/revue-cloture-agent-response-reliability.md)
