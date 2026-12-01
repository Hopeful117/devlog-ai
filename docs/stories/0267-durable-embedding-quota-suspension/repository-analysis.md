# Repository Analysis — Story 0267

## Scope and evidence

Prepared from `feature/gemini-semantic-retrieval` at
`a836fb44ac7250e3d9ad47f76fbe5195341d0bd0` (Story 0266 target commit).
Repository status was clean before this documentation change. Inspection was
limited to the embedding boundary, retrieval/indexing queue, ADR generation and
coverage, provider error contract, flags, relevant architecture, and Story
precedents. No provider calls, Story Agent, or generated DevLog analysis were
used.

## Existing provider contract and shared boundary

- `backend/.../retrieval/client/EmbeddingClient.java` defines the Core interface
  for embeddings. Repository search finds the production implementation in
  `RestEmbeddingClient`; callers include `RetrievalDocumentIndexingServiceImpl`
  and `SemanticRetrievalContextCollector`.
- `RestEmbeddingClient.embed` sends the HTTP request to the stateless AI Engine
  endpoint `/api/v1/embeddings`. It already maps a normalized provider error to
  `EmbeddingProviderFailure(category, providerCode, httpStatus,
  retryAfterSeconds)`. It currently returns empty on transport failures and
  invalid response contracts; a quota-aware Core admission layer can use this
  one outbound boundary without duplicating policy in workers.
- AI Engine `EmbeddingProviderError` and `gemini_embeddings.py` normalize safe
  categories/codes and preserve `retry_after_seconds`; the provider adapter
  does not persist lifecycle state. This matches the required ownership split.
- `RetrievalDocumentIndexingServiceImpl.index` makes the document embedding
  call; `SemanticRetrievalContextCollector` makes query calls in both ordinary
  semantic retrieval and ADR candidate discovery. Exceptions in the collector
  are degraded to empty semantic results, after which the existing lexical
  channel continues. The actual provider call should remain behind the shared
  Core gate.

## Queue, claims, generation and coverage

- `retrieval_indexing_queue` is introduced in migration V87 and extended in
  V98 with repository/revision/generation/document metadata and `claimed_at`.
  Rows have `PENDING`, `PROCESSING`, terminal status values, `attempts`, and
  `last_error`; V98 adds generation-scoped uniqueness.
- `RetrievalIndexingQueueProcessor` releases claims older than five minutes,
  then visits up to ten oldest pending rows. `RetrievalIndexingQueueRepository`
  claims atomically by changing `PENDING` to `PROCESSING`.
- `RetrievalIndexingQueueProcessorDelegate` currently treats every caught
  exception as a technical attempt, returns the row to `PENDING` until
  `MAX_ATTEMPTS` (3), then sets `FAILED`. ADR generation finalization is called
  after a document completes or reaches terminal failure. A quota-specific
  outcome therefore needs a distinct branch: clear the claim, retain `PENDING`,
  record only safe diagnostics, do not increment `attempts`, and do not
  finalize the generation as complete/incomplete because of suspension.
- `AdrIndexingRunService` persists latest coverage per project/repository,
  creates a generation and inventory queue row, creates per-document queue
  rows, and sets coverage `COMPLETE` only after all expected documents are
  done and verified against revision/generation/hash. A pending quota-held row
  naturally keeps the generation incomplete; do not weaken the existing
  manifest and coverage checks or remove existing vectors.
- Inventory work does not call embeddings and can finish while the provider
  scope is suspended; created document jobs remain pending behind the shared
  gate. A crash/release of a queue claim must not convert quota suspension into
  a technical retry.

## Durable scope, state and concurrency design fit

- Java Core already owns persistence, queue lifecycle and retrieval policy.
  Migration V98 establishes the current schema conventions. A new small
  provider-scope state table is warranted because no quota state is present and
  suspension must survive restarts.
- The latest current migration is V102, so the state, lease, and audit schema
  should be introduced as V103; do not alter V87/V98 or rewrite applied
  migrations.
- The MVP configuration in `application.properties` has a single global
  embedding provider/model configuration. The scope must not be a project,
  API-key, or model identity. Use an explicit non-secret quota-scope identifier
  (default `default`) paired with configured provider. Future partitioning can
  supply multiple non-secret identifiers; do not persist or hash the API key.
- No shared transaction may span the HTTP call. A short transaction can lock
  the scope row to admit/reject a call, persist an expiring call lease, and
  commit before transport. On return, a separate transaction releases the
  lease and conditionally updates state using the lease/fencing token.
- Persisted leases make cross-process admission and exclusive probing
  serializable. Expired ordinary leases are reclaimed before probing. An
  expired probe lease returns to `SUSPENDED`, not `AVAILABLE`. A probe must wait
  until earlier admitted calls have completed or their bounded leases expire.
  Core's configured embedding HTTP timeout defaults to 30 seconds; lease expiry
  should be calculated as that timeout plus a fixed 10-second safety margin,
  not as an unrelated hard-coded shorter lease.
- Calls admitted before a quota response cannot be canceled reliably at the
  provider. They may finish; their late outcomes must not clear the newer
  suspension. The achievable guarantee is to deny every admission after the
  suspension transaction commits and to serialize one recovery probe after
  outstanding admitted leases clear.
- Manual recovery is global because the state is not project-scoped. The
  repository has authenticated principal resolution and project-owner checks,
  but no global operator role. Reuse the configured OIDC Resource Server's
  standard JWT scope-to-`SCOPE_` authority mapping and require a human principal
  with `SCOPE_devlog.retrieval.quota.resume`; do not grant authority to all
  authenticated users or project owners. The resume request only authorizes the
  next legitimate operation and is audited; it never creates work or provider
  I/O. The scope must be granted by the identity provider before any operator
  can use the endpoint; implementation does not change IdP/operational config.

## Retry and error classification

- `EmbeddingProviderFailure` already transports category, safe code, HTTP
  status, and optional retry seconds. Core should recognize only the normalized
  quota/rate-limit category for quota suspension. Do not infer quota from
  generic 5xx, timeout, empty response, or arbitrary error text.
- Accept automatic eligibility only from a finite retry duration from zero
  through the configured maximum of 24 hours. Zero and positive sub-second
  values become a one-second delay, preventing an immediate loop. Negative,
  malformed, absent, or above-window values require manual resume; do not cap an
  over-window value. Permit at most three automatic probes per suspension
  episode across quota and transient outcomes. Reaching a deadline permits one
  probe; it is not proof of quota availability.
- Transient failures outside `PROBING` remain on the existing technical
  handling path. During a probe, bounded reliable retry timing may allow a
  limited further probe; otherwise retain suspension for manual review.
  Permanent/authentication/invalid-contract probe failures retain suspension
  and require operator intervention. No retries may be synthesized by a timer.
- A quota outcome should be represented distinctly at the shared boundary (for
  example, a quota-suspended exception carrying only safe state), so every
  indexing caller can avoid consuming technical retries and query callers can
  fall back lexically.

## Retrieval flags and architecture

- `devlog.retrieval.semantic.enabled`, `devlog.retrieval.adr-indexing.enabled`,
  `devlog.retrieval.adr-indexing.backfill.enabled`,
  `devlog.retrieval.adr-indexing.admin-trigger-enabled`, and
  `devlog.retrieval.adr-semantic.enabled` are configured disabled by default.
  Keep them unchanged and disabled; this Story must not activate retrieval.
- ADR-080 D3/D4/D7 assign lifecycle authority to Core, keep Python stateless,
  and require graceful lexical degradation. The proposed durable Core scope
  gate and existing lexical channel preserve those decisions. No automatic
  provider fallback or Python-side pause is needed.
- ADR-080 D7 describes exponential backoff for indexing unavailable endpoints;
  the inspected current queue delegate instead has a fixed scheduled scan and
  a three-attempt cap. Story 0267 is limited to distinguishing quota suspension
  from technical failure; it must not become a general retry-scheduler repair.
  This existing implementation/documentation difference is recorded as
  bounded context, not attributed to Story 0266 or classified as an
  environment-caused test failure.

## Validation evidence and limitation

- The prior Story 0266 verification found no directly attributable application
  regression; targeted tests pass.
- The complete Backend run remains not validated: 3 failures and 50 errors.
  Their causes are unproven. No environmental cause is asserted, and this Story
  does not launch a general stabilization campaign.
- Story 0267's focused Backend and AI Engine verification is recorded in
  `story.md`. It does not replace full Backend validation. Before operational
  semantic retrieval, a separately planned global validation is required.

## ADR assessment

No new ADR is required by the inspected architecture. Durable provider-scope
state, state transitions and admission are an implementation of ADR-080's
existing Core lifecycle authority and failure degradation. Manual operation
requires the dedicated human JWT scope
`devlog.retrieval.quota.resume`; access remains unavailable unless the identity
provider grants it. If implementation
requires changing these authority boundaries or the retrieval trust/fallback
model, stop and request an ADR decision rather than silently broadening scope.
