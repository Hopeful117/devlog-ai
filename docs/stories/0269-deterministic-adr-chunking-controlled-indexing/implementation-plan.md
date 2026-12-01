# Story 0269 — Implementation Plan

**PROPOSED. Not authorized.** Implementation starts only after human
validation of D1–D7 and of decision points P1–P8 below.

## 1. Chunker (Core, pure)

`retrieval/chunking/AdrMarkdownChunker` with
`VERSION = "adr-markdown-v1"`, `MAX_TEXT_BYTES = 6000` and
`TARGET_CHUNK_BYTES = 5500`.

- `List<AdrChunk> chunk(String adrNumber, String content)`
- `AdrChunk(int ordinal, int startByte, int endByte, String breadcrumb,
  String embeddedText, String chunkHash)`, where `chunkHash` is the SHA-256 of
  `VERSION + "\n" + embeddedText`.
- Algorithm as in D1: a fence-aware ATX heading scan, greedy packing, then
  fallback splits at a blank line, a newline, then a code-point boundary. The
  title comes from the first H1, or falls back to `ADR-NNN`.
- The invariant is asserted in code: `utf8(embeddedText) ≤ 6000`, contiguous
  ranges and full coverage of the normalized content. A violation throws, and
  is never truncated.

## 2. Plan and budgets

- `AdrChunkPlan(chunkerVersion, perDocument counts, totalChunks,
  reusableChunks, providerCalls, digest)`, where `digest` is the SHA-256 of the
  ordered `(sourceId, chunkHash)` pairs.
- `AdrIndexingBudgetProperties` under `devlog.retrieval.adr-indexing.budget.*`:
  `max-chunks-per-document=32`, `max-chunks-per-generation=400`,
  `max-provider-calls-per-generation=400`.
- `AdrIndexingRunService.acceptInventory` builds the plan from the inventory
  contents. `AdrRepositoryDocumentInventory.Inventory` must keep the decoded
  content or the chunk list per file; it currently keeps only the hash. It then
  counts reusable chunks, enforces the budgets, and either stores the plan on
  coverage and queues document jobs, or marks the coverage `INCOMPLETE` /
  `CHUNK_BUDGET_EXCEEDED` with zero jobs.

## 3. Migration `V105__create_adr_document_chunks.sql`

```sql
CREATE TABLE retrieval_document_chunks (
    id                 UUID        NOT NULL DEFAULT gen_random_uuid(),
    document_id        UUID        NOT NULL REFERENCES retrieval_documents(id) ON DELETE CASCADE,
    project_id         UUID        NOT NULL,
    source_repository_id UUID      NOT NULL,
    source_id          UUID        NOT NULL,           -- canonical ADR id (dedupe key)
    generation_id      UUID        NOT NULL,
    chunker_version    VARCHAR(50) NOT NULL,
    ordinal            INT         NOT NULL,
    start_byte         INT         NOT NULL,
    end_byte           INT         NOT NULL,
    chunk_hash         VARCHAR(64) NOT NULL,
    vector_space_id    VARCHAR(255) NOT NULL,
    embedding          vector(1536) NOT NULL,
    indexed_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_retrieval_document_chunks PRIMARY KEY (id),
    CONSTRAINT uq_retrieval_document_chunks UNIQUE (generation_id, source_id, ordinal),
    CONSTRAINT ck_retrieval_document_chunks_range CHECK (start_byte >= 0 AND end_byte > start_byte)
);
CREATE INDEX idx_retrieval_document_chunks_scope
    ON retrieval_document_chunks (project_id, source_repository_id, generation_id, vector_space_id);
CREATE INDEX idx_retrieval_document_chunks_reuse
    ON retrieval_document_chunks (source_repository_id, vector_space_id, chunker_version, chunk_hash);
CREATE INDEX idx_retrieval_document_chunks_embedding
    ON retrieval_document_chunks USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

ALTER TABLE retrieval_adr_index_coverage
    ADD COLUMN chunker_version VARCHAR(50),
    ADD COLUMN expected_chunks INT NOT NULL DEFAULT 0,
    ADD COLUMN indexed_chunks INT NOT NULL DEFAULT 0,
    ADD COLUMN planned_provider_calls INT NOT NULL DEFAULT 0,
    ADD COLUMN chunk_plan_digest VARCHAR(64);
```

- The migration is additive, with no backfill. Coverage rows that predate it
  have `chunker_version IS NULL`, are never compatible, and need a new
  generation.
- Flyway version assertion: `"104"` becomes `"105"`.

## 4. Indexing

- `AdrIndexingQueueWorker.processDocument`: re-read the pinned blob, verify
  the hash, chunk it, then for each planned chunk:
  1. Skip it if this generation already has the chunk (resume).
  2. Otherwise, copy the vector from a reusable chunk with the same
     `(repository, vector_space_id, chunker_version, chunk_hash)` (reuse, no
     call).
  3. Otherwise, call `embed([embeddedText], model, DOCUMENT)` once, verify the
     0268 identity, and persist.
  The ADR parent row is upserted with document metadata and **no embedding**.
- A new `ChunkedAdrIndexingService` keeps `RetrievalDocumentIndexingServiceImpl`
  unchanged for the project-wide channel.
- `finalizeCoverage` checks that the chunk count per ADR and generation equals
  the plan, records `indexed_chunks`, and then sets `COMPLETE`. Deletion of
  ADRs absent from the inventory still cascades to their chunks. Chunks of
  superseded generations are deleted at finalization, because the projection is
  reconstructible (ADR-080 D5). Earlier **whole-document** ADR vectors are not
  touched.
- Quota: a `EmbeddingQuotaSuspendedException` leaves the job pending, as in
  0267. Completed chunks persist, so the resume does not repeat calls.

## 5. Retrieval

Replace the body of `findAdrCandidates` (same `AdrVectorHit` projection):

```sql
WITH nearest AS (
  SELECT ch.source_id, ch.embedding <=> CAST(:q AS vector) AS distance
    FROM retrieval_document_chunks ch
    JOIN retrieval_adr_index_coverage c ON c.project_id = ch.project_id
         AND c.source_repository_id = ch.source_repository_id
         AND c.generation_id = ch.generation_id
         AND c.vector_space_id = ch.vector_space_id
         AND c.chunker_version = ch.chunker_version AND c.status = 'COMPLETE'
    -- + existing freshness / active-source joins
   WHERE ch.project_id = :projectId AND ch.source_repository_id = :repo
     AND ch.generation_id = :generationId AND ch.vector_space_id = :vectorSpaceId
   ORDER BY ch.embedding <=> CAST(:q AS vector)
   LIMIT :prefetch)
SELECT n.source_id AS sourceId, d.metadata ->> 'path' AS sourcePath, min(n.distance) AS distance
  FROM nearest n
  JOIN retrieval_documents d ON d.project_id = :projectId AND d.source_repository_id = :repo
       AND d.source_type = 'ADR_DOCUMENT' AND d.source_id = n.source_id
 WHERE n.distance <= :maxDistance
 GROUP BY n.source_id, d.metadata ->> 'path'
 ORDER BY min(n.distance), n.source_id
 LIMIT :limit
```

`prefetch = min(limit × 8, 200)`. The query runs under `VectorQueryIsolation`.
The collector's coverage check adds `chunker_version == AdrMarkdownChunker.VERSION`.

## 6. Dry-run plan endpoint

`GET /api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/plan`
requires owner authorization and `admin-trigger-enabled`. It resolves the
authoritative ingested revision, runs the inventory and chunker, and returns
`{revision, chunkerVersion, documents, totalChunks, reusableChunks,
providerCalls, maxChunksPerDocument, budgetVerdict, digest}`. It queues
nothing, writes nothing and does not touch the `EmbeddingClient`; a test
asserts there are no interactions with it.

## 7. ADR amendment (proposed)

Add **ADR-080 D14 — Deterministic ADR chunking**, covering:

- the Core-owned chunker and its versioning
- the byte bound used instead of a tokenizer
- one call per chunk
- chunk projection, reuse and resume
- per-ADR aggregation before `LIMIT`
- plan and budgets before any provider call

It is written only after design acceptance.

## 8. Test strategy

All tests use mocked embedding clients and Testcontainers
`pgvector/pgvector:pg17`. No live provider is used.

| Level | Test | AC |
|---|---|---|
| Unit | `AdrMarkdownChunkerTest`: determinism, fence-aware headings, packing, fallback splits, byte bound on adversarial inputs (100 KB paragraph, huge code fence, multi-byte runs, CRLF), contiguity, breadcrumb | 1, 2, 3 |
| Golden | `AdrMarkdownChunkerCorpusTest` over `docs/decisions/*.md` at test time: every text ≤ 6,000 B, max per ADR ≤ 32, total pinned with a digest snapshot (updated deliberately) | 1, 2 |
| Unit | Plan and budget: per-document, per-generation and provider-call limits produce `CHUNK_BUDGET_EXCEEDED` with zero jobs | 7 |
| Integration | Worker plus Postgres: one `DOCUMENT` text per call; resume after a mid-document failure; reuse across generations (zero calls for unchanged content, only changed chunks for one edited ADR) | 4, 5, 6 |
| Integration | Coverage is `COMPLETE` only on a full chunk set; a partial generation is invisible; a chunker version change forces a new generation; old coverage is incompatible | 8, 10 |
| Integration | Retrieval: one candidate per ADR with several chunk hits; `LIMIT K` returns K distinct ADRs ordered by best chunk; a long ADR cannot crowd out others; 0268 space isolation still holds | 9 |
| WebMvc and unit | Dry-run endpoint: owner and gate enforcement, response shape, `verifyNoInteractions(embeddingClient)`, no queue writes | 11 |
| Regression | `DocumentBodyCollectorTest`, the 0268 suites, the Flyway version (`105`), full Backend, MCP and AI Engine suites | 12 |

```bash
./backend/mvnw -pl backend test -Dtest='AdrMarkdownChunker*Test,AdrChunkPlan*Test,AdrIndexing*Test,RetrievalDocumentPostgresIntegrationTest,DocumentBodyCollectorTest,AiUserConfigurationPostgresIntegrationTest'
./backend/mvnw -pl backend -am clean verify -B
./backend/mvnw -pl mcp-server -am verify -B
cd ai-engine && python -m pytest -q
```

## 9. Operational constraints

Nothing is enabled. There is no Gemini call, no real embedding, no ingestion,
no operational migration and no deployment. Push or merge only with separate
authorization.

## 10. Decision points for human validation

- **P1 (D1):** use heading-aware packing with no overlap in
  `adr-markdown-v1`. *Recommended:* it is deterministic and simple; overlap can
  come in v2 if evaluation (Epic item 6) shows a need.
- **P2 (D2):** use the 6,000-byte bound, with a 5,500-byte target, as the
  no-tokenizer guarantee, keeping the post-hoc token check. *Recommended.* The
  "tokens ≤ bytes" property is structural, not documented by Google; the margin
  is about 2,190 tokens.
- **P3 (D3):** embed one chunk per call rather than batching. *Recommended:* it
  keeps 0267 quota semantics exact. The cost is about 236 sequential calls for
  a full first indexing run.
- **P4 (D4):** use a child table that stores no chunk text, plus cross-generation
  reuse. *Recommended:* this minimizes free-tier calls and storage.
- **P5 (D5):** aggregate by best chunk distance with
  `prefetch = min(K × 8, 200)`. *Recommended:* the alternatives (mean, or sum of
  top-n) are left to evaluation.
- **P6 (D6):** default budgets of 32 per document, 400 per generation and 400
  provider calls per generation. *Recommended:* about 2× the current corpus.
- **P7:** include the dry-run plan endpoint in this Story, rather than deferring
  it to item 5. *Recommended:* it is the evidence item 5 needs for call counts
  without billing risk.
- **P8:** record this as an ADR-080 D14 amendment rather than a new ADR.
  *Recommended.*
