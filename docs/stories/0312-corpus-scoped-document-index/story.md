# Story 0312 — Corpus-Scoped Document Index

## Status

**DESIGN VALIDATED — 2026-12-26 by the human project owner**, including the acceptance criteria and
the five decisions listed at the end. **Implemented, merged and accepted by the
owner the same day** ([PR 491](https://github.com/Hopeful117/devlog-ai/pull/491)). Not deployed. Not registered in DevLog. See the [implementation report](implementation-report.md).

- **Epic:** [Hybrid RAG V2](../../epics/hybrid-rag-v2/epic.md), Story S2.
- **Architecture:** [ADR-080](../../decisions/ADR-080.md) D16, D17, D18, and D20 for the
  chunker version and ceilings. All accepted on 2026-12-26.
- **Base revision:** `217b8ad7` (`origin/main`).
- **DevLog preflight:** `devlog_story_agent` was not called, because it uses an AI provider.
  Context comes from the repository and one read-only registry listing.

## Objective

Make the vector index safe for more than one document corpus, and usable whenever its content
is still the content being analyzed. ADR results stay the same when the index is usable today.

This Story indexes nothing and calls no provider. It prepares the Story corpus; S3 connects it.

## Problem

Each point was read in the code at the base revision. None was reproduced on the installation.

| # | Defect | Where |
|---|---|---|
| P1 | Completing one index deletes every other chunk of the repository, whatever its corpus | `AdrChunkRepository.deleteOutsideGeneration` |
| P2 | There is one coverage row per source. Scheduling a new index overwrites it, so a failure also removes the previous usable index | `AdrIndexingRunService.schedule` |
| P3 | A document has one parent row, moved to the new generation while it is being built. The previous index then loses its documents one by one | `AdrChunkRepository.upsertParent` |
| P4 | Any new commit makes the index unusable, even when no indexed file changed | `SemanticRetrievalContextCollector` |
| P5 | The search SQL also requires the last imported revision to be the indexed one. When it is not, the search returns nothing and **reports no reason** | `RetrievalDocumentRepository.findAdrCandidates` |
| P6 | A new import makes the index being built obsolete, even with identical content. A Story index needs at least 23 minutes under the observed provider limit, so a merge can stop it | `lockCurrentChunkGeneration`, `finalizeCoverage` |
| P7 | An activation between the coverage check and the vector search also gives an empty result without a reason | `SemanticRetrievalContextCollector` |

P5, P6 and P7 were not in the epic.

### Measurements

Read-only, on a local checkout at the base revision.

| Element | ADR | Engineering Story |
|---|---|---|
| Eligible documents | 93 | 291 |
| Chunks | 278 | 662 |
| Largest document, in chunks | 14 | 13 |
| Content read for a full inventory | 1.1 MB | 2.6 MB |
| Listing paths and Git object identifiers, median | 1.8 ms | 3.9 ms |
| Unchanged corpus over the last 59 merges | 48 | 47 |

The Story figures use the real `story-markdown-v1` chunker. They confirm the epic estimate
(290 documents, 659 chunks) and fit the 800 / 800 ceilings.

## Scope

1. **Corpus descriptor.** Extend `DocumentCorpus` with the tree root, path rule, chunker,
   document label, queue types and ceilings. Two corpora only: `ADR` and `ENGINEERING_STORY`.
2. **Schema.** One additive migration: generations per corpus, corpus on chunks, and parent rows
   per generation.
3. **Generation lifecycle.** Active and candidate generations with atomic activation.
4. **Corpus digest.** Compute it from Git, without reading documents.
5. **Equivalent revision.** Accept an identical corpus at another revision, on every path that
   compares revisions today.
6. **Parameterized inventory and indexing.** Reader, inventory, planner, worker, chunk indexing
   and search take a corpus.
7. **Status and readiness per corpus.** Internal services take a corpus. Public ADR endpoints and
   MCP tools keep their names and fields.

## Out of scope

- Indexing Stories, their trigger, flags, search channel or fusion (S3), and any transmission to
  the provider (S4).
- Repairing or restarting the ADR index of the installation. Its last inventory failed with
  `ADR Git object operation failed`; the cause stays unknown and is not addressed here.
- The project-wide channel, context budgets, ranking, RRF settings, distances and excerpts.
- Provider batching, a new vector store, or database entities such as Insights and Decisions.
- Deployment.

## Design

### Data

A new table, `retrieval_corpus_generations`, replaces `retrieval_adr_index_coverage`.

| Column | Meaning |
|---|---|
| `generation_id` | Primary key |
| `project_id`, `source_repository_id`, `corpus` | Scope |
| `role` | `ACTIVE`, `CANDIDATE` or `SUPERSEDED` |
| `status` | `PENDING`, `IN_PROGRESS`, `COMPLETE` or `INCOMPLETE`, as today |
| `target_revision`, `corpus_digest` | What was indexed. The digest may be empty on migrated rows |
| Other columns | Model, vector space, chunker, plan, counts, dates and error, as today |

Database constraints, not only code, guarantee that:

- a scope has at most one `ACTIVE` and one `CANDIDATE` generation (partial unique indexes);
- an `ACTIVE` generation is `COMPLETE`;
- the corpus has a known value.

Two existing tables change:

- `retrieval_document_chunks` gets a mandatory `corpus`. Existing rows become `ADR`.
- `retrieval_documents`: the uniqueness rule also includes `index_generation_id`. Two generations
  can then hold their own row for the same document. Rows without a generation, used by the
  project-wide channel, keep exactly the same uniqueness. The two SQL statements that use this
  rule change with it.

### Migration of existing data

- A `COMPLETE` coverage row becomes `ACTIVE`. Any other row becomes `CANDIDATE`, with its status.
- **No row is declared complete without evidence.** On the installation, the ADR coverage was
  `INCOMPLETE` when last read, so there will be no active generation after the migration.
- Vectors are kept, including those of generations without a coverage row. They stay reusable:
  at the revision last checked, 252 of 252 chunks could be reused with no provider call.
- The old table is kept, unused, until a later cleanup.

**Going back.** The previous application version cannot index ADRs on the migrated schema, because
it relies on the old uniqueness rule. Going back means restoring the backup taken before the
update. Rebuilding is also possible: the index is a reconstructible projection (D5).

### Corpus digest

SHA-256 of the ordered eligible paths and their Git object identifiers, computed with
`git ls-tree` in the local mirror. It is not the current `inventory_digest`, which needs all the
content and stays for integrity checks.

- It is a pure function of a source, a corpus and a commit. A small bounded cache is enough.
- It can be computed later for a migrated generation, from its target revision. **The existing
  index needs no reindexing to benefit from D18.**
- An unsafe Git entry, a missing commit or a timeout gives no digest. The comparison then fails
  closed.

### Is the index usable for this analysis?

1. The active generation has the expected model, vector space and chunker version.
2. Its target revision is the analyzed revision, **or** both revisions have the same digest.
3. Otherwise the channel is omitted: `COVERAGE_REVISION_MISMATCH` when content differs, or the
   new `CORPUS_DIGEST_UNAVAILABLE` when it cannot be compared.

The digest is computed only when the revisions differ. Delivery is unchanged: the file is read
again at the analyzed revision and chunk hashes are checked.

**The imported-revision condition is removed from the search.** It proves nothing about the
analyzed content, and step 2 proves it directly. Keeping it would also contradict D17, which keeps
the active generation available for the content it covers when a new one fails.

If the active generation changes during a request, the search runs once more on the new one, with
the same question vector. An empty result is reported as "no candidate" only if the generation was
still active.

### Building a new generation

| Situation when a revision is imported | Result |
|---|---|
| Same digest as the active generation, same model, space and chunker | No indexing. The active generation is kept, and a candidate with other content becomes `SUPERSEDED` |
| Same digest as the candidate in progress | The candidate continues |
| Different digest, or a different model, space or chunker | New candidate. The previous candidate becomes `SUPERSEDED` |
| Digest unavailable | Treated as different. The import itself never fails because of the index |

- Writing chunks requires the generation to be the current `CANDIDATE` and `IN_PROGRESS`. It no
  longer depends on the last import: the target commit is immutable, so its content cannot become
  wrong.
- Vectors are reused from any generation of the same corpus, including `SUPERSEDED` ones. Work
  already paid for is not lost when a new candidate starts.
- An explicit retry after a failure creates a new candidate, as today.

### Activation

In one transaction, under a lock on the scope:

1. Check every planned document and chunk, as today.
2. Make the previous active generation `SUPERSEDED` and the candidate `ACTIVE`.
3. Delete the rows of `SUPERSEDED` generations **of this corpus only**.

A failure before the end leaves the previous active generation intact. An empty corpus can be
activated, as today, and then returns no candidate.

### Inventory

- The Git reader accepts the path rule of the corpus. Existing limits apply to each corpus:
  512 documents, 8 MiB, 60 seconds, regular files only.
- For Stories, only `docs/stories/NNNN-*/story.md` is read. Other files in these directories are
  ignored. A symbolic link in place of an eligible file refuses the whole inventory.
- The canonical identifier of a document keeps its formula, so ADR identifiers do not change.
- The content guard and the ceilings apply before any provider call: 32 / 400 / 400 for ADRs,
  unchanged. For Stories: 32 chunks per document, 800 chunks and 800 calls.

### Queue

Story jobs would use their own types, `STORY_INVENTORY` and `STORY_DOCUMENT`. No production code
creates them in this Story, and scheduling refuses a corpus that is not enabled. Only `ADR` can be
enabled here, through its existing flags.

When several corpora have waiting jobs, each run of the worker takes some from each. 291 Story
documents must not delay an ADR correction.

### Status

`get_adr_indexing_status` and its REST endpoint keep every field. `coverage` keeps its meaning:
the latest generation, therefore the candidate when there is one. A new optional field,
`activeCoverage`, describes the generation used for search. Without it, an agent would read a
failed candidate as an unusable channel.

## Acceptance criteria

| ID | Criterion |
|---|---|
| AC-1 | Completing, failing or purging one corpus changes no row of the other. Tested in both directions. |
| AC-2 | A failed or interrupted candidate leaves the active generation searchable, with identical results. |
| AC-3 | A partial candidate is never returned by a search, including during activation. |
| AC-4 | With identical content, the index serves another revision. One changed, added, removed or renamed eligible document gives `COVERAGE_REVISION_MISMATCH`. |
| AC-5 | A changed file outside the corpus does not affect it. A changed Story does not affect the ADR index, and the reverse. |
| AC-6 | An unchanged corpus creates no generation and no job on import. A candidate in progress survives such an import. |
| AC-7 | An unavailable digest omits the channel with a typed reason, and never fails an import or an analysis. |
| AC-8 | The migration preserves every existing vector, declares nothing complete without a `COMPLETE` row, and leaves project-wide rows unchanged. It is tested on coverage that is absent, complete and incomplete. |
| AC-9 | ADR chunk text and hashes are byte-identical: 252 chunks at `e51a90cb`, 277 at `a53625db`. At the indexed revision, ADR candidates, order and distances equal the previous code. |
| AC-10 | A replacement ADR generation with unchanged content reuses all its vectors with no provider call. |
| AC-11 | A Story generation completes on PostgreSQL with a fake embedding client, within its own ceilings. ADR ceilings are unchanged. |
| AC-12 | No production path can schedule or send Story content. A test proves it with every existing flag enabled. |
| AC-13 | Two projects, two sources and two vector spaces stay isolated for each corpus. |
| AC-14 | Existing ADR status fields and MCP tools are unchanged. `activeCoverage` is reported. |
| AC-15 | When the revisions differ, the usability check adds at most 50 ms at p95 without cache. Nothing is added when they are equal. |

AC-15 has a wide margin: listing takes 2 to 4 ms per revision, plus the commit checks.

## Tests

- **PostgreSQL integration:** migration, full lifecycle, activation, purge, crossed corpora, and
  the same vector search with one and two corpora in the shared vector index.
- **Concurrency:** import during indexing, activation during a search, two simultaneous schedules,
  restart in the middle of a candidate.
- **Git:** digest over real repositories, renames, symbolic links, missing commit, timeout.
- **Regression:** existing tests of Stories 0267 to 0271 and 0276 to 0279, and ADR golden values.
- **No provider:** the embedding client is a test double that counts calls.

Existing tests that expect the old behaviour must change where D17 and D18 say so. Each one is
listed in the implementation report, with the reason.

## Implementation outline

| Step | Work | Main files |
|---|---|---|
| 1 | Record ADR golden values with the current code | Tests |
| 2 | Migration `V114` and generation entity | `db/migration`, `RetrievalAdrIndexCoverage*` |
| 3 | Descriptor, Git reader, inventory and digest | `DocumentCorpus`, `AdrGitObjectReader`, `AdrRepositoryDocumentInventory` |
| 4 | Lifecycle, activation and purge | `AdrIndexingRunService`, `AdrChunkRepository`, `ChunkedAdrIndexingService`, `AdrChunkPlanner` |
| 5 | Usability check and search | `SemanticRetrievalContextCollector`, `RetrievalDocumentRepository` |
| 6 | Queue, status and readiness | `RetrievalIndexingQueueProcessor*`, `AdrIndexingStatusService`, MCP tool description |

Steps 2 to 5 must land together: the schema and the code that reads it are one change. Classes
are renamed only when they become shared.

**Effort:** L.

## Risks

- **ADR regression.** Main risk. This Story touches the whole ADR indexing path. Golden values are
  recorded before any change.
- **Shared uniqueness rule.** It also covers project-wide rows. That channel is disabled, but its
  rows must not change (AC-8).
- **Shared vector index.** Two corpora and two generations share one approximate index. Filters are
  applied after the scan, which can hide results. `VectorQueryIsolation` already handles this; a
  test confirms it with a larger Story corpus.
- **Temporary storage.** Active, candidate and superseded generations coexist until activation.
  Expected size is 10 to 15 MB per Story generation. Repeated candidates that never complete
  would accumulate; the status must make this visible.
- **Not validated on the installation.** Tests use synthetic vectors. Nothing here proves that the
  installed ADR index works again.

## Validated decisions

Validated by the human project owner on 2026-12-26:

1. **This design and its acceptance criteria**, including the new Story number 0312.
2. **Remove the imported-revision condition from the search**, instead of adapting it. The epic
   only says it must follow the same rule. This is the one change to an existing guarantee beyond
   the text of D18.
3. **Keep a candidate alive across imports with the same content**, and skip indexing when nothing
   changed.
4. **Extend the shared uniqueness rule** of `retrieval_documents`. The alternative is a separate
   document table for corpora. It isolates the project-wide channel better, but moves existing
   rows and foreign keys. The first option was chosen because it is smaller.
5. **Accept restoring a backup as the way back** after the migration.

Implementation, push, pull request and merge were authorized separately on 2026-12-26. Indexing,
activation and deployment are not.
