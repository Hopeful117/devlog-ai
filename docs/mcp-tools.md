# DevLog MCP Tools

> **Scope:** outils exposés par le serveur MCP (`mcp-server`). Les Resources sont
> documentées dans `docs/mcp-engineering-context-contract.md` et les stories
> 0088/0090.

## `get_engineering_context`

Construit un contexte borné et justifié pour une tâche d'ingénierie.
Contrat détaillé : `docs/mcp-engineering-context-contract.md`.

```text
arguments : projectSlug*, intent*
retour    : EngineeringContext (project, evidence[], metadata)
```

## `resolve_engineering_story`

Résout la référence externe d'une Story vers l'identité persistée du Core.
Le numéro est qualifié par le projet et l'UUID retournée ne doit pas être
générée ou configurée par un client.

```text
arguments : projectSlug*, storyNumber*
retour    : EngineeringStoryResponse { id, projectId, storyNumber, title,
            storyPath, status, baseCommit, targetCommit }
```

This operation is read-only and does not register missing repository Stories.

## `sync_project_stories`

Déclenche explicitement la synchronisation du catalogue des Engineering Stories
depuis la source repository active. Il s'agit du fallback MCP lorsque la
synchronisation automatique du repository n'a pas encore été exécutée.

```text
arguments : projectSlug*, revision
retour    : StoryCatalogSynchronizationResult
```

La synchronisation automatique et cet outil appellent le même service Core et
sont idempotents sur `(projectId, storyNumber)`.

`sync_project_history` déclenche également cette synchronisation de catalogue
après l'import de l'historique. `sync_project_stories` permet de demander le
catalogue seul lorsque l'import historique n'est pas nécessaire.

Sans `revision`, un import réussi met aussi DevLog à jour (Story 0318) : la révision
importée avance, et les index activés suivent. Si l'indexation des ADR est activée,
le texte des ADR modifiés est donc envoyé au fournisseur d'embeddings. Le champ
`checkpoint` dit ce qui s'est passé :

| Valeur | Signification |
|---|---|
| `ADVANCED` | DevLog représente maintenant cette révision |
| `UNCHANGED` | C'était déjà le cas, ou une révision plus récente est enregistrée |
| `NOT_APPLICABLE` | Une révision a été nommée, même la branche par défaut |
| `DIVERGED` | L'historique Git a été réécrit : commits enregistrés, révision conservée |
| `FAILED` | Commits enregistrés, mais mise à jour impossible ; réimporter est sans risque |

`start_adr_indexing` relance un index en échec. Un index en attente ou en cours est
rendu tel quel.

Un import long peut durer plus que la connexion (nginx coupe après 60 s). Sans
réponse confirmée de Core, `sync_project_history` renvoie
`OPERATION_OUTCOME_UNKNOWN` : l'import peut être en cours, réussi ou échoué, et
ne doit pas être rejoué automatiquement. `search_project_history` montre les
commits enregistrés, mais un commit absent ne prouve pas un échec.

## `refresh_project_baseline` / `get_project_baseline_status`

Story 0240. `refresh_project_baseline(projectSlug, targetRevision?)` starts or
reuses a Core Project Understanding execution for the project's single active
repository source (`POST /api/v1/projects/{projectId}/understanding-executions`),
with the caller's bearer token. It returns the analysis id, status and outcome.

A refresh can last longer than the connection (nginx stops waiting after 60 s).
Without a confirmed answer from Core, the tool returns
`OPERATION_OUTCOME_UNKNOWN`: the refresh may be running, finished or failed, and
must not be repeated automatically, because a repeat can run a second AI
analysis. The freshness summary names the latest baseline analysis; check that
analysis with `get_project_baseline_status`.

`get_project_baseline_status(projectSlug, analysisId)` returns a bounded
projection of that analysis (id, type, intent, status, timestamps) and the Core
project freshness summary. Its `followUp` list says, for each repository, whether
observation, import and ADR indexing are up to date, and otherwise the cause, the
next automatic attempt and what a person can do. An analysis that belongs to another project is
rejected as not found. Both tools refuse unauthenticated calls. Proposals
produced by the analysis still require human review through the proposal tools.

## Story Context Agent v1 (canonical)

The canonical runtime route is the versioned asynchronous protocol:

```text
submit_task -> AI Engine callback -> get_snapshot -> result
```

MCP tools:

```text
story_context_agent_get_projection
story_context_agent_submit_task
story_context_agent_get_snapshot_authenticated
story_context_agent_get_result_authenticated
story_context_agent_follow_up_authenticated
story_context_agent_prepare_task_binding
```

`story_context_agent_prepare_task_binding` is an evaluation-only preparation
operation. It creates the Core task and credential binding without dispatching
provider work. The MCP runtime owns the technical bearer; callers receive only
the bounded task identity and must provide an idempotency key.

The high-level `devlog_story_agent` consumer orchestrates the same protocol and
must be preferred by runtime validation. It must not call the legacy
`/api/v1/projects/{projectSlug}/story-agent` route.

## `analyze_story_context` (legacy compatibility)

Analyse le contexte d'une Engineering Story pour les phases Discuss/Plan et
retourne le résultat structuré et persisté de l'analyse.

```text
arguments : projectSlug*, storyId*, intent*, question*, files, guidance
retour    : StoryContextAnalysisResult
```

This tool and the legacy REST routes remain compatibility surfaces only. They
are not canonical runtime entry points and must not be selected when the v1
Story Context Agent protocol is available.

## `search_project_history` *(Story 0090)*

Recherche déterministe dans l'**historique déjà importé** par DevLog :
messages de commits (sujet + corps) et chemins de fichiers modifiés.

```text
arguments : projectSlug*      — projet ciblé
            query*            — mots-clés séparés par des espaces
            limit             — optionnel, défaut 20, max 100
retour    : ProjectHistorySearchResult
            { query, totalMatches, truncated,
              results[] : { commitSha, subject, authorName, committedAt,
                            repositoryId, relevance,
                            matches[] { matchedOn: COMMIT_MESSAGE|PATH,
                                        matchedValue },
                            resource } }
```

### Sémantique de recherche

- Tokenisation simple de la requête (termes alphanumériques ≥ 2 caractères) ;
- **ET** logique : un commit ne correspond que si **chaque** terme matche
  quelque part (message ou chemin) — sémantique proche de `git log --grep`;
- matching par contenance insensible à la casse ; « concept » en V1 =
  terme présent dans un message, un chemin, ou égal au nom de fichier sans
  extension. **Ce n'est pas une recherche sémantique** (aucune IA, aucun
  embedding).

### Ranking déterministe

Par terme, le champ le plus fort compte ; la somme classe les résultats :

```text
nom de fichier exact = 30   >   chemin = 20   >   sujet = 15   >   corps du message = 10
```

Départage final : date décroissante puis hash — la récence n'est qu'un
tie-breaker, jamais un facteur principal (un ancien commit très pertinent
devance un commit récent faiblement apparié).

### Navigation

Chaque résultat expose `resource = devlog://projects/{slug}/commits/{sha}` :
l'URI s'utilise telle quelle dans `resources/read` pour obtenir le contexte
déterministe complet du commit (fichiers classifiés, références ADR/roadmap…).

### Ce que le tool ne fait pas

- aucune recherche sémantique/IA/embeddings ;
- pas de suivi de renommages (`git log --follow`) ;
- pas de contenu de diff (passez par la resource commit-context) ;
- pas de filtres booléens/temporels en V1 ;
- limité aux données importées par DevLog pour le projet demandé.

## Découverte des capacités

La resource `devlog://server/info` fournit une vue concise des tools, prompts et
resources opérationnels enregistrés. Les schémas détaillés restent exposés par
les opérations MCP standard de listing.
