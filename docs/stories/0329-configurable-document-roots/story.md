# Story 0329 — Configurable ADR and Story Roots

## Status

**IMPLEMENTED on 2027-01-01, awaiting human review. Not accepted.** The project owner validated D1 to D6 as
recommended, then authorized the implementation and the ADR-080 amendment of D6 on 2027-01-01. Nothing is merged,
published or deployed; the targets "on the installation" are not verified. See
[the implementation report](implementation-report.md). Not registered in DevLog.

**DevLog preflight:** run `f305f02c` (revision `81d6b7f5`, confidence `LOW`) retained `DocumentCorpus.java` and ADR-080
only, and did not establish the other constraints. The analysis below comes from the repository at `81d6b7f5` and from
the installation.

## Objective

A repository that keeps its ADRs and Engineering Stories outside `docs/decisions` and `docs/stories` gets the same
discovery of these documents by question as `devlog-ai`.

## Problem

Project `trading-os` keeps them in `docs/architecture/adr` and `docs/architecture/stories`. It has nothing under the two
fixed roots.

Observed on 2027-01-01, revision `42f3e848f365c3abaa045bdc759329eee91e1e63`, without a requested file:

| Observation | Result |
|---|---|
| ADR index status | generation `COMPLETE`, **0 expected documents**, 0 chunks, used by searches |
| Story index status | no generation |
| Story registry (`list_project_stories`) | empty |
| `get_documentary_engineering_context` with a question on trade plan authorization | no `ADR_DOCUMENT` or `STORY_DOCUMENT` among the 20 items returned (60 projected, the other 40 not all visible) |
| Warnings of that call and of the same `get_engineering_context` call | none says that a document root is missing |

The absence of any discovered document rests on the first three rows and on the code: `CorpusLexicalIndex` returns a
complete, empty index when the root does not exist. The repository does hold the documents: 119 ADR files and 329 Story
directories.

## Causes

Paths are under `backend/src/main/java/com/hopeful117/devlogai/`.

Fixed roots:

| Place | What is fixed |
|---|---|
| `repositorycontext/DocumentCorpus` | roots and path patterns of both corpora; used by lexical discovery, Git inventory, indexing and semantic retrieval |
| `repositorycontext/collector/DocumentBodyCollector` | prefix filter on semantic ADR hits; path of an ADR built from its number (relation-based delivery) |
| `repositorycontext/collector/RepositoryStructureCollector` | exclusion of ADR files from requested-file evidence |
| `story/service/StoryCatalogSynchronizationServiceImpl` | Story catalog scan |
| MCP `EngineeringStoryManagementTool` | `docs/stories/` in the tool descriptions |

Configurable roots alone would not be enough for `trading-os`:

- **ADR file names.** Only `ADR-NNN.md` is a document. 72 of the 119 files match; 47 carry a slug
  (`ADR-073-ctrader-authentication-and-account-binding.md`) and would stay ignored without any warning.
- **Story catalog.** Of the 316 `NNNN-*/story.md` files, 12 have no title heading of the expected form, and six numbers
  are used more than once (0062, 0142, 0148, 0171, 0247, 0248). The synchronization throws on either case, so no Story
  of the project would be registered.
- **Lettered directories.** 12 Stories in directories such as `0103b-...` or `0107A-...` are not numbered Stories for
  either the catalog or discovery.

## Constraints

- ADR-080 D15 and D20 name `docs/stories/NNNN-*/story.md`; D17 makes the path rule part of the Core-owned corpus
  descriptor; D18 reuses a generation when the digest of eligible paths and blobs, or the commit, is the same.
- ADR-080 D20: a corpus has its own recorded human authorization before content is sent to an embedding provider.
- ADR-096: project administration from Claude is confirmed by the user.

## Decisions

D1 to D6 are validated. The amendment of D6 is in ADR-080.

- **D1 — Where the roots live.** Core stores one optional ADR root and one optional Story root **per repository source**,
  because indexes are keyed by source. Defaults: `docs/decisions` and `docs/stories`. A root is a relative directory
  inside the repository, without `..`, absolute path or symbolic link. Rejected: a file in the repository, since
  repository content would then decide what gets indexed and sent to a provider. Rejected: automatic detection.
- **D2 — How they are set.** Through an MCP tool confirmed by the user under the ADR-096 administration setting, and
  optionally when the project is added. No file edit and no restart.
- **D3 — ADR file names.** `ADR-NNN-slug.md` is accepted beside `ADR-NNN.md`, for every project. Two files with the same
  number are both left out, with a warning. Without this, 47 of 119 `trading-os` ADRs stay invisible.
- **D4 — Irregular Stories.** The catalog skips what it cannot register, with a warning, instead of failing. A heading
  without a title takes its title from the directory name. Every Story sharing a number is skipped. Lettered directories
  stay unsupported. Alternative: fix these files in `trading-os` and keep the catalog strict.
- **D5 — Sending content to the provider.** Setting or changing a root never starts an embedding. Lexical discovery
  works at once; each semantic index of the new root waits for an explicit start, even on a followed repository.
- **D6 — Record.** Amend ADR-080 (D15, D17, D18, D20) for the roots and, if D3 is accepted, the file names.

## Rules

1. A source without configured roots behaves as today: same eligible documents on `devlog-ai`, same corpus digest, no
   new generation and no provider call.
2. A generation built for one root never serves another, including at the same commit. Today's empty `trading-os`
   generation must not count as coverage after the change.
3. A configured root that does not exist at the analysed revision yields a warning. It is never a silent empty corpus.
4. Every consumer reads the same roots for a source: lexical discovery, semantic retrieval, inventory, indexing,
   relation-based delivery, requested-file handling and the Story catalog.
5. Existing ceilings stay: documents, bytes, chunks, provider calls and context budget.

## Acceptance Criteria

Automated tests, on fixtures:

1. With custom roots, a question finds an ADR and a Story under them, without a requested path; documents under the
   default roots of that source are then not part of the corpus.
2. Without configured roots, the eligible paths, digests and results of the existing tests are unchanged.
3. A root outside the repository or crossing a symbolic link is refused when set, and again when read.
4. After a root change, the previous generation is not used, and no provider call happens before an explicit start.
5. A missing configured root produces a named warning.
6. Per D3, a slugged ADR is discovered, indexed and delivered by its number; a duplicated number produces a warning.
7. Per D4, a catalog with a title-less and a duplicated Story completes and reports each skipped path.

On the installation, at revision `42f3e848f365c3abaa045bdc759329eee91e1e63`, without a model or embedding call:

| Case | Today | Target |
|---|---|---|
| Eligible ADR documents of `trading-os` | 0 | 119 (72 without D3) |
| Registered Stories of `trading-os` | 0 | 301 under D4, with 15 files reported as skipped |
| Documentary lookup: "Which ADRs and Engineering Stories govern how a trade plan is authorized by the Risk domain?" | no document among the visible items | at least one `ADR_DOCUMENT` and one `STORY_DOCUMENT` from `docs/architecture/` |
| `devlog-ai` index status | current generations | same generation identifiers |

## Risks and unknowns

- **Semantic ceilings.** ADR indexing stops at 400 chunks and 400 provider calls per generation, Story indexing at 800
  (ADR-080 D20). `trading-os` has 1.6 MB of ADRs and 2.3 MB of Stories and may exceed both. Its chunks were not counted,
  because the readiness tools only see the current roots. Lexical discovery has enough room: 512 documents and 8 MiB per
  corpus.
- Stories grow: 316 numbered directories today against a 512-document ceiling.
- The relevance of discovery on `trading-os` is not measured; the thresholds were calibrated on other corpora.
- The replay targets assume the files at that revision; the repository moves quickly.

## Out of Scope

Several roots per corpus, other document categories, raising ceilings, ranking and thresholds, passage selection in
requested files (Story 0328), editing `trading-os` documents.
