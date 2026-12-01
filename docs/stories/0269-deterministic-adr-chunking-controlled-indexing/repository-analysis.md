# Story 0269 — Repository Analysis

Reference: `origin/main` at `7525f3dabacf8a95b0f75e74f3b1e03448954c3d`, which
includes Story 0268. Evidence comes from the repository only. No generative
Story Agent call or provider call was made.

## 1. Corpus measurements (`docs/decisions`, 85 ADRs)

| Measure | Value |
|---|---|
| Total size | 997,123 bytes |
| Smallest / largest ADR | 1,763 B / 62,630 B (ADR-063) |
| ADRs > 16 KB / > 24 KB / > 32 KB | 18 / 10 / 4 |
| Headings (levels 2–3) per ADR | min 3, median 19, max 70 |
| Estimated chunks at ≤ 5,500 UTF-8 bytes, heading-packed | **236 total**, max **14** per ADR |

These estimates come from a throwaway script that approximates D1. The golden
tests of the real implementation will pin the exact numbers. The proposed
budgets (32 per document, 400 per generation) leave about 2× headroom over the
current corpus.

## 2. Current ADR indexing pipeline (Story 0263, extended by 0268)

1. `AdrIndexingRunService.schedule` creates or reuses a generation per
   (project, source), bound to revision, model and `vector_space_id`. It queues
   one `ADR_INVENTORY` job.
2. `AdrIndexingQueueWorker.processInventory` →
   `AdrRepositoryDocumentInventory.inventory` reads **every** ADR blob at the
   pinned commit (8 MB / 60 s limits). It decodes strict UTF-8, hashes the
   content and computes the canonical source ID. `acceptInventory` then queues
   one `ADR_DOCUMENT` job per ADR.
3. `processDocument` re-reads the blob, verifies the hash, and calls
   `RetrievalDocumentIndexingServiceImpl.index` with the **whole content**: one
   embedding call and one vector per ADR.
4. `finalizeCoverage` marks the generation `COMPLETE` only when every job is
   `DONE` and every ADR row matches the revision, generation, model and hash.
   It then deletes ADR rows absent from the inventory.
5. `RetrievalIndexingQueueProcessorDelegate` makes 3 attempts. A failed
   `ADR_DOCUMENT` makes the coverage `INCOMPLETE`.

Consequences:

- One oversized ADR (§1) fails its job, so the coverage is `INCOMPLETE` and the
  ADR semantic channel stays empty for the repository.
- The chunk plan can be computed inside `acceptInventory` at no extra I/O,
  because the inventory already holds every blob's content.
- Nothing bounds the number of provider calls per generation.

## 3. Provider and contract constraints

- `ai-engine/app/schemas/embedding.py`: `texts` is 1–100 items. The Gemini
  adapter makes **one HTTP call per text** in a loop.
- `RestEmbeddingClient` takes **one quota admission per Core call**, whatever
  `texts.size()` is. Batching N chunks would make N provider requests under one
  admission, and turn a 0267 recovery probe into N requests. This motivates D3.
- Gemini: `GEMINI_MAX_INPUT_TOKENS = 8192`, `autoTruncate=false`,
  `promptTokenCount` validated after the call. The `DOCUMENT` role prefix
  `title: none | text: ` is 20 bytes.
- Story 0266 (§ token limit) forbids a guessed tokenizer and an auxiliary
  `countTokens` request, and records "No Java chunking is introduced". That was
  a scope statement for 0266, which this Story supersedes through the Epic
  roadmap.

## 4. Retrieval path (Story 0268)

- `RetrievalDocumentRepository.findAdrCandidates` returns one hit per ADR
  **row**. It filters on project, repository, revision, generation, model and
  `vector_space_id`, joins `COMPLETE` coverage, freshness and the active
  source, and runs under `VectorQueryIsolation` (strict iterative scan).
- `SemanticRetrievalContextCollector.discoverAdrCandidates` →
  `DocumentBodyCollector` checks the canonical source ID against the path,
  reads the pinned body and fuses with lexical through RRF on references.
  **No indexed text is ever exposed as evidence.**
- With chunks, grouping per ADR must happen in SQL before `LIMIT`. Otherwise
  one long ADR could fill all K slots, which is the chunk equivalent of the
  0268 defect.

## 5. Persistence

- `retrieval_documents`: unique on (project, repository, source_type,
  source_id). There is one ADR row per document, so chunks cannot be rows of
  this table without breaking the uniqueness and the canonical ID semantics.
  This motivates a child table.
- `retrieval_adr_index_coverage`: has expected, indexed and failed document
  counts, but no chunk or plan fields. The last migration is `V104`.
- `retrieval_indexing_queue`: unique on (generation, project, source_type,
  source_id). Keeping one job per ADR, with chunks inside the job, preserves
  this constraint and the retry semantics.

## 6. Control surface

- Flags (all `false` by default): `adr-indexing.enabled`,
  `adr-indexing.backfill.enabled`, `adr-indexing.admin-trigger-enabled`,
  `adr-semantic.enabled`, plus the empty `embedding.space.*`.
- `POST /api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/backfill`
  is owner-authorized and gated by `admin-trigger-enabled`. The dry-run plan
  endpoint (D6) follows the same guards.

## 7. Tests available for reuse

`AdrRepositoryDocumentInventoryTest`, `AdrIndexingAdminServiceTest`,
`AdrIndexingAdminControllerWebMvcTest`, `RetrievalDocumentPostgresIntegrationTest`
(coverage and generation scenarios, top-K helpers from 0268),
`RetrievalIndexingQueueProcessorTest`, `DocumentBodyCollectorTest` (semantic and
lexical RRF).

## 8. Divergences and open items (not addressed here)

- The Story 0266 status differs between the repository (`IN_PROGRESS`) and
  DevLog (`COMPLETED`). Stories 0266 and 0267 have no recorded human
  acceptance.
- `Tokens ≤ UTF-8 bytes (+ special tokens)` for Gemini's tokenizer is a
  structural property of byte-fallback subword tokenizers, not a documented
  Google guarantee. D2 keeps the post-hoc `promptTokenCount` guard and a margin
  of about 2,190 tokens (decision point P2).
