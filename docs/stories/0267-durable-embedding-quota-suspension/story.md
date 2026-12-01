# Story 0267 — Durable Embedding Quota Suspension

## Status and workflow record

**ACCEPTED — 2026-12-01 by the human project owner.**

**Accepted on 2026-12-01 by the human project owner** (decision B2, recorded
during Story 0270 Phase B preparation). Acceptance covers the implementation
merged to `main` through PR #257. It does not authorize live provider calls,
indexing, flag activation, deployment or operational migration; those remain
governed by Story 0270 Phase B.
DevLog is completed with target commit
`fd23afb21929a472c21311b66a53b6a568f399ad`.


Implementation was explicitly authorized after human validation of the
Implementation Plan. DevLog records repository Story `0267` as `IN_PROGRESS`
with UUID `b75c0707-39c3-4d28-ad23-c2f529e5f2af` and base commit
`a836fb44ac7250e3d9ad47f76fbe5195341d0bd0`. This status does not claim Story
acceptance.

Linked to the
[Semantic Retrieval Provider Integration Epic](../../epics/semantic-retrieval-provider-integration/epic.md).

## Goal

Prevent quota exhaustion at the configured embedding provider from causing
repeated calls, exhausted indexing retries, falsely complete generations, or
loss of lexical retrieval. Persist one provider quota-scope suspension in Java
Core, preserve unfinished work, and permit only an explicit, exclusive,
bounded recovery probe using legitimate embedding work.

## Story 0266 validation boundary

No application regression directly attributable to Story 0266 was demonstrated;
the targeted tests pass. The complete Backend suite remains **not validated**:
its recorded run had 3 failures and 50 errors. Their causes are not established
and must not be described as environmental or otherwise explained without
evidence. This Story does not authorize another general Backend stabilization
campaign. A global validation is required before operational activation of
semantic retrieval.

## Requirements

1. **Quota scope.** Model suspension against the configured embedding provider
   and its configured quota scope, never a DevLog project. The MVP has one
   scope for the configured embedding provider. Credentials and models are not
   assumed to have independent quotas. Permit future independent scopes using
   a non-secret scope identifier. Never persist an API key, credential, or
   secret-derived identity.
2. **Core authority.** Java Core owns durable state, admission, suspension,
   recovery, queue handling, and policy. AI Engine continues to normalize
   provider errors and safe retry metadata; it must not persist a competing
   suspension state.
3. **Durable lifecycle.** Persist an implementation-compatible state machine
   equivalent to `AVAILABLE`, `SUSPENDED`, and `PROBING`, plus provider/scope
   identity, current reason/category, suspension and optional eligibility
   times, safe bounded provider metadata, recovery authorization, and
   concurrency/fencing data. State survives process restart.
4. **Quota signal.** A normalized quota/rate-limit result transitions the
   scope to `SUSPENDED`. Only a finite, non-negative, bounded, provider-supplied
   `retry_after_seconds` (or equivalently reliable provider expiry) may set an
    automatic eligibility time. Accept values through 24 hours; greater,
    negative, or invalid values require manual authorization. Clamp zero and
    positive sub-second values to a strict one-second minimum to prevent an
    immediate retry loop; do not cap an over-window value into an earlier retry.
    Do not infer a reset time. Missing or invalid timing also requires manual
    authorization.
5. **Admission and probe.** While suspended, no new embedding request reaches
   the provider. A due or manually authorized recovery does not itself call the
   provider: exactly one legitimate pending embedding operation may acquire
   `PROBING`; concurrent embedding operations wait/fail closed. Success of that
   probe restores `AVAILABLE`. A quota response suspends again. No synthetic
   embedding request is allowed.
6. **Bounded recovery.** An automatic probe is eligible only after its
   reliable provider deadline, and only on demand from real embedding work.
    One probe is allowed per eligibility window. A further quota result creates
    a new suspension and may use only its own reliable deadline. A transient
   error during probing may schedule another bounded probe only if it includes
   reliable bounded retry timing; otherwise require manual authorization.
    Limit all automatic probes in one suspension episode (quota and transient
    outcomes combined) to three. After the third probe, require manual
    authorization regardless of its Retry-After. A permanent/authentication/
    invalid-contract failure during probing keeps the scope suspended and
    requires operator intervention.
   No periodic synthetic probes, retry loops, or assumptions about quota
   renewal are permitted.
7. **Interruption and concurrency.** A crashed or timed-out probe must not leave
   the scope permanently `PROBING`. Persist a short probe lease and fencing
   token; after lease expiry, recover to `SUSPENDED`, retaining the cause and
   requiring a new due/manual authorization. Short database transactions
   acquire/release admission and update state; no database transaction or lock
   spans provider HTTP. A successful old in-flight call must not clear a newer
   suspension. Do not claim to cancel provider calls already admitted/submitted.
8. **Queue preservation.** Quota suspension is not a permanent document
   failure. Queued work remains durable and retryable; quota events do not
   increment the technical retry budget or mark queue entries `FAILED`.
   Existing vectors are not deleted. A generation with outstanding work stays
   non-complete; coverage can become `COMPLETE` only under the existing complete
   manifest/coverage checks. Preserve claims, leases, revision/generation guards,
   idempotency, and existing stale-work behavior.
9. **All embedding paths.** Enforce the gate at the common Core embedding
   boundary, covering ADR indexing, any other indexing workers, and both
   semantic query paths. Verify all callers during implementation. Do not put
   duplicate suspension policy in individual workers.
10. **Retrieval and fallback.** Query embedding denied by suspension degrades
    to the existing lexical path. Do not select another embedding provider or
    make any provider call while suspended except the one admitted recovery
    operation.
11. **Manual operations.** Provide a human/operator-authorized, auditable
    manual resume authorization and a read of current scope status. Manual
    authorization only makes one real operation eligible to probe; it does not
    send an embedding. Reject unauthorized, duplicate, or invalid state
    transitions. Record the authenticated actor, time, and bounded reason.
    Reuse authenticated-principal resolution and the existing OIDC Resource
    Server authority mapping; require human principal plus
    `SCOPE_devlog.retrieval.quota.resume`. No project membership substitutes
    for this global permission. Do not bind suspension or the operator
    endpoint to a DevLog project.
12. **Data minimization.** Persist only normalized category, allowlisted/bounded
    provider code, HTTP status, safe retry duration, transition metadata, and
    operator audit details. Never persist raw response bodies, prompts,
    document/query text, credentials, or API keys. Do not place secrets in logs
    or diagnostics.
13. Preserve all semantic/indexing flags as disabled by default. No provider
    fallback, real Gemini call, embedding, ingestion, billing/operational
    configuration change, or deployment is part of this Story.
14. Do not investigate or repair unrelated Story 0264/0265 findings. Do not
    implement vector-space isolation or document chunking.

## State model and transitions

| State | Meaning and allowed work |
|---|---|
| `AVAILABLE` | Normal provider admission is allowed. Each admitted call receives a durable short lease. |
| `SUSPENDED` | All new provider calls are blocked. Existing admitted calls may finish. Work remains queued; query retrieval degrades lexically. A reliable due time or explicit operator authorization can make one later legitimate call eligible to probe. |
| `PROBING` | Exactly one legitimate call owns a fenced probe lease. Other calls remain blocked. Probe success returns to `AVAILABLE`; quota failure returns to `SUSPENDED`; transient/permanent failures follow Requirement 6. An expired probe lease returns to `SUSPENDED`. |

Transitions and causes are audited. Automatic eligibility is not proof of
available quota: it authorizes one real probe only. No state transition itself
performs provider I/O.

## Human design decisions

- **D1 — Quota scope:** provider plus configured, non-secret quota-scope
  identity; no DevLog project, API key, credential, or assumed model boundary.
  MVP uses one scope and permits future partitions.
- **D2 — Durable suspension:** Core persists provider/scope, lifecycle state,
  reason, timestamps, safe provider metadata, and fencing/lease information.
  Python remains stateless.
- **D3 — Recovery:** honor only reliable bounded provider timing; otherwise
  require manual authorization. Eligibility permits one real, exclusive probe,
  never a synthetic call or assumed quota reset. Retry-After zero/sub-second
  becomes one second; no more than three automatic probes occur per suspension
  episode, after which manual authorization is required. Define bounded
  transient, permanent, and interrupted-probe outcomes.
- **D4 — Queue preservation:** quota is non-terminal; preserve queued work,
  technical retry counts, existing vectors, and generation completeness
  semantics.
- **D5 — All embedding paths:** gate document and query calls centrally,
  preserve lexical retrieval, forbid provider fallback, and deny new calls
  after suspension commits while recognizing already-admitted calls cannot be
  canceled remotely.

## Acceptance criteria

1. A simulated provider quota/rate-limit response persists `SUSPENDED` for the
   configured provider scope, with safe category/code/status and a valid retry
   deadline only when supplied and accepted by policy.
2. Restarting Core preserves suspension, reason, retry eligibility/manual
   requirement, and safe metadata. No secret, raw provider body, text, or
   credential-derived identifier is present in rows, audit events, or logs.
3. With the scope suspended, document and query embedding call paths make zero
   provider requests; query paths return through lexical retrieval without
   provider fallback.
4. A quota-suspended document queue entry remains pending, its technical
   attempt count does not increase, existing vectors remain, and generation
   coverage does not become complete or incomplete solely due to the
   suspension.
5. A reliable due time enables no more than one `PROBING` admission per
   eligibility window, and only when a real embedding operation is waiting.
   An expired due time alone does not call the provider.
6. A valid manual authorization requires an authenticated human with the
    dedicated `SCOPE_devlog.retrieval.quota.resume` authority, is audited, and
    enables at most one real probe. It does not create an embedding request.
   Unauthorized/duplicate resume attempts do not change state.
7. Concurrent callers across multiple Core instances cannot acquire more than
   one probe lease. Normal calls already admitted before suspension may finish,
   but later admissions are denied. A late success from an old lease cannot
   clear a newer suspension.
8. Probe outcomes implement the specified transitions: success to `AVAILABLE`;
   quota back to `SUSPENDED` with only reliable new timing; bounded transient
   recovery or manual hold; permanent/auth/contract failures held for manual
   review. Concurrent and repeated failures do not create an unbounded loop.
9. Restart/process interruption during `PROBING` is recovered after lease
   expiry to `SUSPENDED`; an expired probe is never mistaken for success.
10. All embedding callers found in the repository use the common Core gate.
    Tests cover ADR indexing, any other indexing worker, and both query paths.
11. Existing queue claim/lease, revision/generation, idempotency, manifest and
    coverage semantics remain intact. No DB transaction spans provider HTTP.
12. Lexical retrieval and existing provider selection behavior remain
    available; no automatic provider fallback is introduced.
13. All tests use simulated providers/transports. No live API key, Gemini call,
    real embedding, ingestion, billing activation, operational configuration,
    deployment, or semantic/indexing flag activation occurs.
14. The complete Backend test result from the prior Story 0266 verification is
    recorded as **not validated (3 failures, 50 errors; causes unproven)**.
    Story 0267 does not launch a general stabilization campaign. Global
    validation remains a gate before operational semantic retrieval.

## Scope

Java Core durable quota-scope state and persistence; common embedding admission
and result handling; bounded manual/due recovery; queue integration; operator
status/resume surface; and focused simulated-provider tests. Add only the
schema and security/configuration needed for these behaviors.

## Implementation verification record

This record preceded the human acceptance recorded in the Status section.

- Backend compile passed with `./backend/mvnw -pl backend -DskipTests compile`.
- Focused Backend tests passed for `EmbeddingQuotaScopeServiceTest` (7),
  `RetrievalIndexingQueueProcessorTest` (6), and `RestEmbeddingClientTest` (4).
  `RetrievalDocumentBackfillJobTest` also passed (2).
- These Spring tests applied and validated Flyway V103 against isolated
  PostgreSQL 17 Testcontainers instances. No operational database was migrated.
- `uv run --offline --extra dev python -m pytest -q
  tests/test_gemini_embeddings.py` passed (22 tests), including invalid
  Retry-After normalization.
- At the initial Story 0266 verification boundary, the Backend result was
  **not validated (3 failures, 50 errors; causes unproven)**. A separately
  authorized final stabilization later reran the clean Backend suite: 2,100
  tests, 0 failures, 0 errors, 2 skipped; packaging and JaCoCo passed. The
  current failure was a stale migration-version assertion expecting V102 after
  V103 was added; the assertion now expects V103. The historical 3/50 result
  was not reproduced and its original causes remain unproven.
- The complete MCP suite initially exposed a missing test-context quota
  configuration in `DevLogStoryAgentCoreHttpIntegrationTest`. Explicit
  test-only properties fixed the context; the rerun passed 179 tests with no
  failures/errors and packaging passed.
- Five focused MVC tests now verify the global human-plus-dedicated-scope gate,
  denial for unauthenticated, unscoped-human and non-human callers, invalid
  reason rejection, authorized audited-resume delegation, and one-probe
  exclusivity. The service test also rejects duplicate manual authorization.
- The AI Engine full suite passed (1,094 tests). Frontend lint and format checks,
  335 frontend unit tests, production build, and 2 Playwright SPA smoke tests
  passed as release-quality evidence. The first E2E attempt found port 18084
  occupied; rerunning on the configured alternate port 18085 passed without
  changing or stopping the existing listener.
- `git diff --check` passes. Publication and remote checks are recorded in the
  Claude Code handoff; human acceptance was recorded on 2026-12-01 (see Status).
- No live provider request, real embedding, ingestion, operational flag/config
  change, operational migration, or deployment occurred.

## Out of scope

Embedding provider implementation or error normalization changes beyond a
demonstrated contract gap; general retry redesign; vector-space identity/
isolation; chunking; provider fallback; expanded corpus; indexing/retrieval
activation; real provider calls; broad Backend stabilization; and Story
0264/0265 work.

## Dependencies and architecture

- [ADR-080 — Hybrid Retrieval Architecture](../../decisions/ADR-080.md),
  especially D3, D4, D7 and D8.
- [Story 0262 — Independent Embedding Provider Configuration](../0262-independent-embedding-provider-configuration/story.md).
- [Story 0263 — Source-Scoped Non-Mutating ADR Indexing](../0263-source-scoped-non-mutating-adr-indexing/story.md).
- [Story 0266 — Gemini Embedding Provider and Explicit Retrieval Role](../0266-gemini-embedding-provider-explicit-retrieval-role/story.md).
- [Repository Analysis](repository-analysis.md).
- [Implementation Plan](implementation-plan.md).

## ADR assessment

No new ADR is proposed. This Story applies the accepted Java-Core lifecycle
authority, stateless Python provider boundary, and lexical degradation in
ADR-080; it does not introduce a new retrieval architecture or alter provider
trust/fallback policy. Reassess only if implementation discovers a material
conflict with an accepted ADR.
