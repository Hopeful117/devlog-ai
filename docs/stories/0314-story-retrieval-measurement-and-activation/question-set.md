# Questions et passages attendus — Story 0314

**Statut : `OWNER_VALIDATED` — validé par le propriétaire du projet le 2026-12-26, avant tout appel
réel. Figé.** Toute modification imposera une nouvelle version et une nouvelle validation.

- **Révision des documents :** `a53625db`, comme pour la Story 0311.
- **Construction :** écrit en lisant les Stories, sans exécuter de recherche classée sur les
  nouvelles questions. Aucun résultat sémantique réel n'existe.
- **Biais connu :** l'agent a écrit les questions, les passages et le système. La validation du
  propriétaire est le seul regard indépendant.
- **Transcription :** `manifest.json` et `passages.json` de
  `ai-engine/evaluations/scenarios/story-0314-story-hybrid-v1`. Les 32 questions de la Story 0311
  ne changent pas.

## Nouvelles questions, pour information

Aucun seuil ne s'y applique. Les Stories attendues ne servent dans aucune question de la Story 0311.

### Principales (9)

| ID | Question | Story attendue |
|---|---|---|
| X01 | Où le propriétaire peut-il noter ce que le code et l'historique ne disent pas ? | 0050 |
| X02 | How can an assistant find out when a piece of code first appeared without running version-control commands itself? | 0090 |
| X03 | Combien de temps un texte reste-t-il affiché sur le petit écran si personne n'appuie sur rien ? | 0141 |
| X04 | Can I ask for a clarification about an answer I already received without starting all over again? | 0156 |
| X05 | How does someone notice that a tool call broke, without going to look for it? | 0189 |
| X06 | Why is an oversized reply cut down before it reaches the assistant? | 0235 |
| X07 | Que devient un travail confié à l'IA quand le programme qui l'exécute s'arrête brutalement ? | 0226 |
| X08 | Can a newcomer try the product before subscribing to any model vendor? | 0289 |
| X09 | D'où l'application sait-elle qu'un conteneur a besoin d'un autre pour fonctionner ? | 0109 |

### De contrôle (3)

| ID | Question | Story attendue |
|---|---|---|
| X10 | Que se passe-t-il si le passage à une nouvelle version échoue en cours de route ? | 0296 |
| X11 | Why did the suggested files used to contain only tests and never the code under test? | 0013 |
| X12 | Where does the list of models offered to the user come from? | 0163 |

## Passages attendus

**Règle :** le passage est livré si au moins une des phrases ci-dessous se trouve en entier dans
le texte livré de la Story attendue, sans tenir compte des retours à la ligne. Livrer la bonne
Story avec un autre extrait compte comme « Story trouvée, passage manqué ».

Les questions sans réponse (N01 à N03, T08) n'ont pas de passage.

### Questions de la Story 0311

| ID | Story | Section et phrase attendues |
|---|---|---|
| V01 | 0224 | **V1 Decision** : « DHCP reservation -> stable Docker endpoint for V1 »<br>**Goal** : « Use the Livebox DHCP reservation as the V1 Docker endpoint » |
| V02 | 0075 | **Motivation** : « TF-IDF + cosine similarity on the full text (title + content + rationale) provides a more robust similarity measure »<br>**Objective** : « Improve knowledge duplicate detection from simple title token overlap to TF-IDF cosine similarity » |
| V03 | 0098 | **Maximum category share ceiling** : « Add `maximumCategorySharePct` to `EvidencePrecisionPolicy` »<br>**Enforcement point** : « strong relevance bypass can override kindAllowance but NOT the ceiling » |
| V04 | 0257 | **Goal** : « at the investigation's exact pinned source and revision, then return only the requested bounded line range »<br>**In Scope** : « Extract the requested range from the resolved source, not from the bounded initial content prefix » |
| V05 | 0233 | **Python (primary guard) — `_validate_output()`** : « Result is fully empty: no findings and no objective understanding summary. » |
| V06 | 0009 | **AC-1: Dedicated host-port defaults** : « must no longer bind DevLog services to host ports `8080`, `8000`, `5432` »<br>**Context** : « publish common development ports directly on the host » |
| P01 | 0047 | **Motivation** : « the interaction still feels like a technical list rather than a focused human review workflow » |
| P02 | 0147 | **Correction** : « puis toujours appeler `waitFor` pour effectuer le reap »<br>**Problème** : « les exécutions répétées pouvaient donc laisser des processus zombies » |
| P03 | 0126 | **Goal** : « Persist a durable, attempt-level technical trace for AI interactions »<br>**Scope** : « Capture one trace for every concrete LLM attempt »<br>**Retry Lifecycle** : « Attempts are ordered by `attempt`, have distinct trace IDs » |
| P04 | 0205 | **Goal** : « Keep the retrieval index current without full backfills after each change »<br>**Problem** : « makes the index self-maintaining through event-driven listeners » |
| P05 | 0095 | **Problem (measured baseline, re-verified at current HEAD)** : « global rank lets ~70 Git candidates consume the entire budget before any knowledge item ranks »<br>**Objective** : « can no longer be starved to zero by abundant Git evidence » |
| P06 | 0242 | **Design** : « The workspace must resolve to exactly the requested commit, otherwise the request fails closed » |
| P07 | 0241 | **Problem** : « The analysis had already FAILED, yet freshness reported `CURRENT` » |
| P08 | 0295 | **Persistence inventory and disposition** : « Back up the entire database; do not prune persisted-but-untrusted proposals » |
| S01 | 0186 | **D3 — Ingest payload carries optional session identity** : « This denormalizes the session identity onto every event row »<br>**D2 — Runtime captures identity at startup** : « reads `CLAUDE_CODE_SESSION_ID` and `AI_AGENT` from `os.environ` once at startup »<br>**Goal** : « Associate each MCP tool event with the identity of the agent session that produced it » |
| S02 | 0217 | **Objectif** : « Le runtime Python reste l'unique autorite de decision et d'execution du retry »<br>**Invariants** : « Le runtime Python est l'autorite unique du retry » |
| S03 | 0278 | **Problem** : « A semantic rank-3 ADR always loses to the third lexical-only ADR » |
| H01 | 0202 | **In Scope** : « Iterates over all projects, then ADRs »<br>**Goal** : « Run a one-time `RetrievalDocumentBackfillJob` that indexes all existing ADRs, Insights, Stories, and Decisions » |
| H02 | 0273 | **D2 — Balance the fusion inputs** : « Fuse the semantic ranking with the **lexical top N** »<br>**D3 — Guarantee one confident semantic hit** : « it is admitted even if the fused order would not reach it »<br>**Owner decision (2026-12-02): depth 3 and a held-out set** : « the owner set the default lexical depth to **3** » |
| C01 | 0304 | **Scope** : « DevLog builds the confirmation dialog from data read from Core »<br>**Acceptance criteria** : « only an accepted dialog with a ticked box leads to a submission » |
| C02 | 0260 | **ADR inventory and deterministic in-memory index** : « Bound index construction by at most 512 ADR paths » |
| T01 | 0017 | **AC-6: Deletion is atomic and removes project-owned data coherently** : « Permanent deletion executes within one transaction » |
| T02 | 0140 | **Scope** : « Define category-specific snapshot requirements for Git, repository documents, domain knowledge and mutable/external evidence »<br>**Acceptance Criteria** : « Mutable or externally changing evidence records sufficient snapshot state to detect divergence »<br>**Invariants** : « Investigation-time state is distinguishable from current retrieval » |
| T03 | 0171 | **Invariants** : « Un acteur MCP agissant pour un humain est de type `AI_AGENT`, jamais implicitement `HUMAN` »<br>**Objectif produit** : « Le transport MCP ne doit plus transformer implicitement un token `client_credentials` en principal `HUMAN` » |
| T04 | 0045 | **Motivation** : « They now fail with provider timeout » |
| T05 | 0166 | **Exigences fonctionnelles** : « L'AI Engine chiffre et stocke la cle »<br>**Exigences de securite** : « Core ne recoit jamais la valeur de la cle » |
| T06 | 0246 | **Contexte et objectif** : « Le journal local montre l'arrêt volontaire du processus Java, puis la sortie du lanceur, sans démarrage d'un remplaçant » |
| T07 | 0293 | **Approved design decisions** : « A release contains a versioned, attested installation bundle and a versioned release manifest »<br>**Objective** : « verifiable first-installation path for DevLog AI » |

### Nouvelles questions

| ID | Story | Section et phrase attendues |
|---|---|---|
| X01 | 0050 | **Motivation** : « important project context is often known only by the project owner and is not recoverable from »<br>**Objective** : « so users can persist project notes inside DevLog » |
| X02 | 0090 | **Objective** : « Give MCP clients a deterministic tool to answer historical questions »<br>**Resolution (summary)** : « deterministic token search over already-imported commits » |
| X03 | 0141 | **Device Lifecycle** : « The initial timeout is ten seconds » |
| X04 | 0156 | **Objectif produit** : « Permettre a un utilisateur de poursuivre une execution du DevLog Story Agent avec une question de suivi bornee »<br>**Contexte** : « l'utilisateur doit relancer une execution complete pour demander une clarification » |
| X05 | 0189 | **Problème** : « Un échec MCP peut passer inaperçu pendant des heures si l'utilisateur ne consulte pas »<br>**Objectif fonctionnel** : « Ajouter une section **Activity Alerts** au Workspace » |
| X06 | 0235 | **Context** : « This saturates MCP context windows and degrades the signal-to-noise ratio for consumers »<br>**Implementation (delivered)** : « iteratively trims `evidence[]` then `sections[]` » |
| X07 | 0226 | **Goal** : « Ensure that every accepted AI task reaches a durable terminal state or an explicitly recoverable state »<br>**Problem** : « which are not durable across process failure or restart » |
| X08 | 0289 | **Objective** : « without a real AI provider or provider credential »<br>**Acceptance criteria** : « A new standard installation starts without selecting a real provider or supplying provider credentials » |
| X09 | 0109 | **Functional Requirements** : « DockerCollector SHALL parse `depends_on` directives from docker-compose files »<br>**In Scope** : « parse `depends_on` and environment variable cross-references between services » |
| X10 | 0296 | **Database and recovery behavior** : « If migration has started and fails, or its outcome is uncertain, stop rather than automatically restarting an incompatible application version » |
| X11 | 0013 | **Context** : « The global pre-ranking cap can then be entirely consumed by tests » |
| X12 | 0163 | **Objectif produit** : « Fournir un catalogue produit controle par DevLog pour presenter les providers » |

## Points d'attention

- **S03 :** la Story explique la cause par le classement obtenu avec des poids égaux. La décision
  elle-même (poids 1,5) ne répond pas au « pourquoi » et n'est donc pas un passage attendu.
- **T04 :** la Story décrit l'échec, pas sa cause, qui figure dans un autre fichier non indexé.
- **P06, X10 :** un ADR ou une autre Story peut aussi répondre en partie. Seule la Story attendue
  est comptée.
- **X03 :** la durée est celle de la première version livrée, pas forcément la valeur actuelle.
- **X04, X05, X12 :** Stories rédigées en français, questions en anglais. **X01, X03, X07, X09,
  X10 :** l'inverse.
