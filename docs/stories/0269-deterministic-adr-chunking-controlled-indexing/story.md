# Story 0269 — Deterministic Document Chunking and Controlled ADR Indexing

## Status and workflow record

**ACCEPTED — 2026-12-01 by the human project owner.**

Prepared on 2026-12-01 from `origin/main` at
`7525f3dabacf8a95b0f75e74f3b1e03448954c3d`, which includes the accepted Story
0268 (PR #258). Repository Story number `0269` was free in the canonical DevLog
registry. It is now registered in DevLog as `REGISTERED` with UUID
`64087e54-57e6-408d-9522-9b7fabd67ea1`.

On 2026-12-01 the human reviewer validated the design (D1–D7), the
Implementation Plan and decision points P1–P8, which authorizes implementation.
DevLog recorded the Story as `IN_PROGRESS` with base commit `7525f3da`. After
reviewing the implementation and validation record below, the human project
owner accepted the Story on 2026-12-01. Acceptance does not authorize push,
merge, flag activation, provider activation, indexing or operational
migration; those remain separate gates.

Linked to the
[Semantic Retrieval Provider Integration Epic](../../epics/semantic-retrieval-provider-integration/epic.md)
as roadmap item 4.

Supporting artifacts:

- [Repository Analysis](repository-analysis.md)
- [Implementation Plan](implementation-plan.md)

## Goal

Make the ADR semantic channel indexable within the provider's input limit,
without truncation, guessing or uncontrolled provider usage. Java Core splits
each pinned ADR into deterministic, versioned chunks and embeds each chunk.
Retrieval returns one candidate per ADR. Before any provider call, Core knows
exactly how many embedding calls a generation needs and refuses generations
that exceed an explicit budget.

This Story does **not** activate indexing, Gemini or any flag. That is Epic
item 5.

## Problem statement (verified on `7525f3da`)

1. Each ADR is embedded **whole**, as one text and one vector. The corpus has
   85 ADRs totalling about 1 MB. 18 exceed 16 KB, 10 exceed 24 KB and 4 exceed
   32 KB; the largest, ADR-063, is 62 KB. Gemini Embedding 2 accepts 8,192
   input tokens, with `autoTruncate=false`.
2. A single oversized ADR fails closed, which makes its generation `INCOMPLETE`
   and disables ADR semantic retrieval for the whole repository.
3. Story 0266 forbids a guessed tokenizer and an auxiliary `countTokens` call.
   Its post-hoc `promptTokenCount` check runs after the provider call.
4. Nothing bounds the number of provider calls a generation may make. One
   embedding job is queued per ADR, and the total is known only implicitly.

## Design decisions (proposed — require human validation)

### D1 — Core-owned, deterministic, versioned ADR chunker

Java Core chunks the content it already reads from the pinned Git blob. The
chunker is a pure function of `(ADR content, chunker version)`:

1. Normalize line endings to `\n`. No other content normalization.
2. Split into sections at Markdown ATX headings of levels 1–3, ignoring
   headings inside fenced code blocks.
3. Pack consecutive sections greedily up to the chunk byte bound (D2).
4. Split a section that is still too large at the last blank line, then the
   last newline, then the last code-point boundary under the bound. Never split
   inside a UTF-8 sequence.
5. Prefix each chunk with a breadcrumb `ADR-NNN — {title} › {section path}`.
   The breadcrumb is part of the embedded text and counted in the bound.
6. No overlap in `adr-markdown-v1`.

The chunker version (`adr-markdown-v1`) is part of the generation's identity.
Changing any rule above requires a new version, and a new version requires a
new generation, as an incompatible vector space does in 0268 D3. The chunker
is not part of the vector-space identity: it changes segmentation, not vector
compatibility.

### D2 — A provable input bound without a tokenizer

Every text sent for embedding — breadcrumb, chunk and the provider adapter's
role prefix — is at most **6,000 UTF-8 bytes**. The chunker targets 5,500 bytes,
which leaves headroom for the adapter prefix. Gemini's tokenizer cannot emit
more tokens than input bytes, apart from a few special tokens, so this bound
stays below 8,192 tokens by construction. No tokenizer is guessed and no
auxiliary call is made, which respects Story 0266. The post-hoc
`promptTokenCount` check remains as a second guard.

### D3 — One chunk per embedding call

Each chunk is embedded in its own Core call (`texts.size() == 1`). This keeps
Story 0267 semantics exact: one quota admission equals one provider request,
and a recovery probe stays one provider request. Batching is out of scope.

### D4 — Chunk-level persistence, resume and reuse

- Chunks are stored in a new `retrieval_document_chunks` projection table, a
  child of the ADR `retrieval_documents` row. Each row holds ordinal, byte
  range, chunk hash, chunker version, generation, `vector_space_id` and
  embedding. **Chunk text is not stored.** The pinned blob, the byte range and
  the hash reproduce it, and ADR text is never exposed as evidence (ADR-080
  candidate-only channel).
- A chunk whose `(vector_space_id, chunker_version, chunk_hash)` already holds a
  vector in this repository is **reused** in the new generation without a
  provider call. A revision that changes a few ADRs costs only their changed
  chunks.
- A document job that fails part-way keeps its completed chunks, and a retry
  embeds only the missing ones. Partial chunks are never visible, because
  retrieval requires `COMPLETE` coverage.

### D5 — Retrieval returns one candidate per ADR

The ADR vector query ranks chunks of the current, complete generation in the
expected vector space. It groups them by parent ADR, using the best (minimum)
chunk distance, and applies `LIMIT K` **to ADRs, not to chunks**. The chunk
pre-fetch is bounded at `min(K × 8, 200)` with the 0268 iterative scan. The
`AdrCandidate` contract, canonical source-ID validation, RRF fusion and pinned
body reading in `DocumentBodyCollector` are unchanged.

### D6 — Controlled indexing through a deterministic plan and explicit budgets

- When an inventory is accepted, Core computes the **chunk plan** for every
  ADR: chunk count, byte sizes and a plan digest. This needs no provider call,
  because the inventory already reads every blob.
- Explicit budgets apply:
  - `max-chunks-per-document`: default 32
  - `max-chunks-per-generation`: default 400
  - `max-provider-calls-per-generation`: default 400, counting only chunks not
    reusable under D4
  If the plan exceeds any budget, the generation becomes `INCOMPLETE` with a
  `CHUNK_BUDGET_EXCEEDED` reason **before any job is queued**, and no provider
  call is made.
- Coverage records the chunker version, expected and indexed chunk counts, the
  planned provider calls and the plan digest. A generation is `COMPLETE` only
  when every planned chunk has a vector for that generation.
- A read-only, owner-authorized **dry-run plan** endpoint returns this plan for
  a source revision without queuing work or calling a provider. It is gated by
  the existing `adr-indexing.admin-trigger-enabled` flag, and gives Epic item 5
  its call-count evidence.

### D7 — Unchanged and disabled by default

All semantic, indexing, backfill and admin-trigger flags stay disabled, and the
vector-space configuration stays empty. Whole-document ADR vectors from earlier
generations are no longer read by the ADR channel. They are left in place and
not deleted (0268 D5). The project-wide channel (Insights, Stories, Decisions)
and the lexical ADR path are unchanged.

## Requirements

1. Implement `AdrMarkdownChunker` (`adr-markdown-v1`) as a pure, deterministic
   component with D1/D2 semantics.
2. Compute and persist a chunk plan at inventory acceptance. Enforce D6
   budgets before queuing.
3. Embed chunks one per call, persist them per chunk, and reuse vectors across
   generations within the same space and chunker version.
4. Complete coverage only on a full chunk set. Bind the chunker version to the
   generation.
5. Aggregate chunk hits per ADR before `LIMIT`. Keep the `AdrCandidate`
   contract.
6. Add the dry-run plan endpoint behind the existing admin gate and owner
   authorization.
7. Make no AI Engine change, no flag activation and no change to quota policy,
   RRF or the project-wide channel.

## Acceptance Criteria

1. **Determinism:** the same content and chunker version always yield the same
   chunks, byte ranges, hashes and plan digest. Golden tests over the real
   `docs/decisions` corpus pin chunk counts and the plan digest.
2. **Bound:** no embedded text, including breadcrumb and adapter prefix,
   exceeds 6,000 UTF-8 bytes. This holds for adversarial inputs: one 100 KB
   paragraph, a giant fenced code block, multi-byte text with no breaks, and
   headings inside code fences.
3. **Coverage of content:** concatenating the chunk byte ranges reproduces the
   normalized ADR content exactly, with no gaps and no overlap.
4. **One call per chunk:** each embedding request carries exactly one text and
   role `DOCUMENT`.
5. **Reuse:** a new generation whose content is unchanged makes zero provider
   calls. Changing one ADR calls only its changed chunks.
6. **Resume:** after a failure part-way through a document, a retry embeds only
   the missing chunks.
7. **Budgets:** a plan over any budget yields `INCOMPLETE` /
   `CHUNK_BUDGET_EXCEEDED` with zero queued document jobs and zero provider
   calls.
8. **Completeness:** coverage becomes `COMPLETE` only when every planned chunk
   has a vector for the generation. ADR retrieval ignores partial generations.
9. **One candidate per ADR:** with several matching chunks from one ADR,
   retrieval returns that ADR once. `LIMIT K` returns K distinct ADRs ranked by
   best chunk distance. Isolation from 0268 still holds.
10. **Chunker versioning:** a different chunker version forces a new
    generation. Coverage that predates this Story (no chunker version) is never
    `COMPLETE`-compatible.
11. **Dry run:** the plan endpoint makes no provider call, queues nothing,
    requires project ownership and the admin gate, and reports counts and
    digest.
12. Flyway migrates through `V105` on PostgreSQL 17 with pgvector. Existing
    suites stay green, and no real provider call, ingestion, operational
    migration or flag activation occurs.

## Out of scope

- Free Tier activation, real indexing runs and functional evaluation (Epic
  items 5–6).
- Chunking for Insights, Stories or Decisions; batching; overlap; re-ranking.
- Changes to the AI Engine contract, quota policy, RRF weights or lexical
  retrieval.
- Deleting earlier whole-document ADR vectors.

## Governing decisions

- ADR-006 and ADR-067 (Core authority; the AI Engine stays repository-blind).
- ADR-080 D4, D5, D8 and D13. A proposed amendment, **D14 — Deterministic ADR
  chunking**, is described in the Implementation Plan and requires human
  acceptance.
- Stories 0263 (source-scoped ADR indexing), 0266 (no guessed tokenizer, no
  truncation), 0267 (one admission per provider call) and 0268 (vector-space
  isolation).

## Implementation and validation record (2026-12-01)

Technical validation preceded and informed the human acceptance recorded above.

Implemented as planned (D1–D7, P1–P8):

- `retrieval/chunking/`:
  - `AdrMarkdownChunker` (`adr-markdown-v1`) and `AdrChunk`
  - `AdrChunkPlan`, `AdrChunkPlanner` and `AdrIndexingBudgetProperties`
  - `AdrChunkRepository` (native pgvector persistence)
  - `ChunkedAdrIndexingService`
  - `AdrIndexingPlanService` and `AdrIndexingPlanResponse`
- `AdrRepositoryDocumentInventory` chunks the content it already reads.
- `AdrIndexingRunService` binds the chunker version to the generation, applies
  the plan and budgets before queuing, completes a generation only on a full
  chunk set, and drops superseded-generation chunks.
- `AdrIndexingQueueWorker` routes documents through the chunked service.
- `findAdrCandidates` reads chunks and aggregates them per ADR before `LIMIT`.
- `GET /api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/plan`
  (`AdrIndexingPlanController`) reuses the admin guard, extracted as
  `AdrIndexingAdminService.resolveTarget`.
- Migration `V105__create_adr_document_chunks.sql`; ADR-080 amendment D14.
- No AI Engine change, no flag activation, and empty vector-space
  configuration.

Implementation-level decisions:

- **Golden pinning (AC1):** the algorithm is pinned by a synthetic golden
  fixture (exact breadcrumbs, byte offsets and plan digest). The real
  `docs/decisions` corpus is checked for **invariants** (determinism, byte
  bound, full coverage, ≤ 32 chunks per ADR, ≤ 400 in total), not exact counts,
  so that adding an ADR does not break the build. Current corpus: **85 ADRs →
  244 chunks**.
- **Split points:** blank-line and newline splits must fall in the second half
  of the window, so a stray early blank line cannot create a tiny chunk.
- **Parent ADR row:** it carries document metadata only. An existing
  whole-document embedding and its `vector_space_id` are left untouched
  (0268 D5).

Validation (Testcontainers `pgvector/pgvector:pg17`, mocked embedding clients
only):

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,159 tests,
  0 failures, 0 errors, 2 skipped**; JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **179 tests, 0 failures**.
- AI Engine `python -m pytest -q`: **1,095 passed** (unchanged code).
- AC4–AC6: one `DOCUMENT` text per call; a retry after a partial failure embeds
  only the missing chunks; an unchanged new generation makes **0** provider
  calls, and one edited section makes exactly **1**.
- AC9: with the planner forced onto HNSW, an ADR with 20 nearest chunks does
  not crowd out the next two ADRs at `LIMIT 3`.
- Frontend: not run; no frontend file changed.

Not validated:

- No real provider call, real embedding, ingestion, operational migration or
  deployment was performed.
- The "tokens ≤ UTF-8 bytes" property of Gemini's tokenizer is structural, not
  documented (P2). The post-hoc `promptTokenCount` guard remains.
- The dry-run endpoint was exercised through WebMvc with mocked inventory, not
  against a real Git mirror.
