# Story 0320 — One Freshness State

## Status

**IMPLEMENTED — awaiting the human project owner's acceptance.** Design validated and implementation authorized on
2026-12-29, with D1 to D4 accepted as proposed. This does not authorize activation, indexing on the installation,
release or installation. Not registered in DevLog.

- **Epic:** [Mémoire toujours à jour](../../epics/living-project-memory/epic.md), Story S3, defect P6.
- **Architecture:** [ADR-062, amendment D13 to D15](../../decisions/ADR-062.md#amendment--one-freshness-state-2026-12-29),
  accepted with this Story.
- **Depends on:** [Story 0319](../0319-visible-failures-bounded-retry/story.md), accepted.
- **Base revision:** `dec7de00` (`origin/main`).
- **DevLog preflight:** `DEVLOG_CONTEXT_ERROR`. No DevLog tool is available in this session. Every statement below
  comes from reading the repository. Nothing was reproduced or run.

## Objective

The agent and the interface give the same answer to "is DevLog up to date with this repository?", with the same
revisions. When something is late, both name it.

## Problem

| # | What the code does | Consequence |
|---|---|---|
| 1 | Two computations. `ProjectFreshnessClassifier` and `ProjectFreshnessAggregation` give the project status. `EngineeringContextContractMapper` computes another one from the revisions found in the answer, with other rules. A Story answer takes its **status** from the first and its **warnings** from the second. | An answer can be `FRESH` and carry `PROJECT_CONTEXT_STALE` (P6). |
| 2 | A source is `CURRENT` as soon as the last analysis matches the repository, even when the import is behind or never happened. | DevLog can say "up to date" while its commit history is late. |
| 3 | The index does not count. The follow-up section shows it as `OK` when an active index exists, without comparing its revision. | A late index is only visible in a separate retrieval warning. |
| 4 | The interface shows the repository commit and the analyzed commit. It shows neither the imported nor the indexed one, and its status type does not know `PARTIALLY_FRESH`. | The owner cannot compare what the agent says with what the screen says. |

## Design

### Two separate questions

1. **Is DevLog up to date with the repository?** One status per project. It does not depend on the question asked.
2. **Which revision does this answer describe?** An agent may ask for an older revision on purpose. That is normal,
   and it is not a delay.

The second computation mixes the two today. It is removed.

### One computation

`ProjectFreshnessService` compares four revisions for each source:

| Revision | Meaning |
|---|---|
| `repositoryRevision` | Head last seen in Git |
| `importedRevision` | Last complete import |
| `analyzedRevision` | Last analysis |
| `indexedRevision` | Revision covered by the active ADR index |

An index built on an older revision with **identical ADR content** covers the imported revision. The existing
`CorpusDigestService` comparison decides. When that comparison is unavailable, the index counts as late.

Existing field names are kept: `currentRevision`, `ingestedRevision` and `analyzedRevision` in the freshness summary,
`observedRevision` and `contextRevision` in `get_engineering_context`. Only the missing ones are new.

The result is a status and a closed list, `behind`, that names what is late:

| `behind` | Condition |
|---|---|
| `OBSERVATION` | Observing the repository has been failing for long enough to need attention (Story 0319), or an answer without a requested revision has read a commit other than the recorded head |
| `IMPORT` | `importedRevision` is missing or differs from `repositoryRevision` |
| `ANALYSIS` | `analyzedRevision` differs from `repositoryRevision` |
| `ADR_INDEX` | ADR indexing is enabled, and the active index is missing or does not cover `repositoryRevision` |

| Status | Rule | State given to the agent |
|---|---|---|
| `CURRENT` | `behind` is empty | `FRESH` |
| `PARTIALLY_FRESH` | Something is late, but not both the import and the analysis | `STALE` |
| `STALE` | Both the import and the analysis are late | `STALE` |
| `NO_BASELINE` | No analysis yet | `NOT_ESTABLISHED` |
| `UNKNOWN` | A revision needed for the comparison cannot be read | `UNKNOWN` |

A repository that was never checked is `UNKNOWN`, as Story 0238 defined; `get_engineering_context` said `NO_BASELINE`.
`NO_BASELINE` and `UNKNOWN` take precedence and still list what is late. Several repositories are combined by the
existing Story 0238 rules, with every late item kept.

The status is computed when read, from the stored revisions. The stored status column is no longer the source of an
answer. No migration is needed.

The guidance keeps its meaning: it says whether a new **analysis** is needed. A late import or index alone gives
`REFRESH_NOT_NEEDED`.

### Warnings

Warnings come from the same result, so they cannot contradict it:

- `PROJECT_CONTEXT_STALE` with `STALE` and `NO_BASELINE`;
- `PROJECT_CONTEXT_PARTIALLY_FRESH` with `PARTIALLY_FRESH`;
- none of them with `CURRENT`.

`COVERAGE_REVISION_MISMATCH` stays as it is. It says that one search could not use the index, not that DevLog is late.

### The revision of an answer

An answer pinned to another revision keeps the project status, and says which revision it describes:

- **Story answers:** `revisionConsistency` and `revisionMismatch`, unchanged (Story 0242).
- **`get_engineering_context`:** a new `answerRevision` field. `repositoryRevision` then always means the repository
  head. Today it holds the revision of the answer when there is only one.

### Where it appears

| Surface | Change |
|---|---|
| Story agent and `get_engineering_context` | Same status, warnings, four revisions per source and `behind` |
| `devlog://projects/{slug}/freshness` and baseline status | Same fields; the description lists all five statuses |
| Interface | One status sentence, the four revisions and what is late; `PARTIALLY_FRESH` supported |
| Follow-up section (Story 0319) | The index step uses the same comparison, so it is no longer `OK` when the index is late |
| Maintenance | Reads the same status; it still creates a finding for `STALE` only |

Example in the interface: *"Partly up to date: the last analysis is older than the repository. The import and the index
are up to date."*

### Compatibility

- Fields are added, and no existing status or warning is renamed. The Python schema refuses unknown freshness fields,
  so Core and the AI Engine must be installed together, as releases already do. The new fields are optional there, so
  tasks created before the update stay readable.
- The model receives `behind` with the freshness fields it already receives. It receives no failure detail.
- Reading freshness calls no provider, starts nothing and moves no revision.

## Owner Decisions

1. **D1 — A late analysis still means "not fully up to date".** Following the repository never starts an AI analysis.
   So `PARTIALLY_FRESH` will be the usual status between two analyses, and `STALE` the usual state for the agent, with
   `behind: [ANALYSIS]`. *Proposed:* yes. Insights from an older analysis may no longer be true, and `behind` tells the
   reader that code and documents are up to date. The alternative is to ignore the analysis in the status and only show
   its date. It reads better, but it can present old conclusions as current.
2. **D2 — A late index lowers the status.** *Proposed:* yes when ADR indexing is enabled, no effect when it is disabled.
   Otherwise an answer could be `FRESH` while a warning says the index is late, which is defect P6 again.
3. **D3 — `repositoryRevision` always means the repository head** in `get_engineering_context`, and `answerRevision`
   carries the revision of the answer. *Proposed:* yes. This changes the value of one existing field when an agent asks
   for an older revision.
4. **D4 — ADR-062 amendment (D13 to D15).** `CURRENT` becomes stricter and `PARTIALLY_FRESH` wider than in the accepted
   text. *Proposed:* accept it with this Story.

## Acceptance Criteria

1. For the same project at the same moment, the Story agent, `get_engineering_context`, the MCP freshness resource and
   the interface give the same status, `behind` list and four revisions.
2. No answer combines `FRESH` or `CURRENT` with `PROJECT_CONTEXT_STALE` or `PROJECT_CONTEXT_PARTIALLY_FRESH`. A test
   covers every combination of the rules above.
3. A missing or late import is never `CURRENT`, even just after an analysis.
4. With ADR indexing enabled, a late index is never `CURRENT`. An index with identical content is not late. With
   indexing disabled, the index has no effect.
5. An answer pinned to an older revision keeps the project status, names its own revision and adds no staleness warning
   because of the pin.
6. An answer without a requested revision that read another commit than the recorded head is not `CURRENT`.
7. The rules exist in one place. The mapper, the projection, the MCP server, Python and the interface compute no status.
8. A task created before the change is still readable, and its result is still accepted.
9. Reading freshness makes no provider call, no Git fetch and no write.
10. The interface shows the five statuses in plain language, is usable by keyboard and does not rely on colour alone.

Verification uses unit, PostgreSQL, MCP, Python and interface tests with controlled data. It calls no real provider and
does not touch the kept installation.

## Risks

- **More `STALE` answers.** A project that is `CURRENT` today with a missing import becomes `PARTIALLY_FRESH`. This is
  intended. The first import corrects it.
- **The A/B/C benchmark refuses to run unless the state is `FRESH`.** It will need an up-to-date import, analysis and
  index first. Its rule stays unchanged.
- **First read slower.** The ADR content comparison reads the local Git tree, with a 5-second limit and a cache.
- **A stopped detector.** When observation is disabled, DevLog cannot know that the repository moved. The answer keeps
  showing when the repository was last checked. S4 addresses this.

## Verification

- Core rules: every combination of delays, pinned and unpinned answers, warnings for every status.
- Real Git and PostgreSQL, fake embeddings: import, index, unchanged ADR content, late import, unreachable repository.
- MCP over HTTP, Python schema with old and new tasks, interface tests, and the section seen with simulated data.
- Not checked: the installed application and the real embedding provider.

## Out of Scope

Starting analyses automatically, Story indexing in the status, enabling the detector on the installation (S4),
removing the hidden read synchronization described by ADR-062, new retry rules.

## Effort

**M.** Core first (one computation, then its consumers), then the MCP contract and the Python schema, then the
interface. One pull request.
