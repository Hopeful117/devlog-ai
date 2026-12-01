# Implementation Plan — Story 0267

## Authorization gate

**Human-validated — implementation authorized; acceptance pending.**

Implementation authorization was recorded in DevLog by transitioning Story
0267 to `IN_PROGRESS` at base commit
`a836fb44ac7250e3d9ad47f76fbe5195341d0bd0`. This plan does not authorize
operational configuration, deployment, push, or merge.

## 1. Provider quota scope and durable schema

1. Add a Core-owned provider-scope state entity/repository and Flyway migration
   `V103`. Scope identity is `(configured_provider, non_secret_scope_id)`;
   MVP `scope_id` is the configured default `default`. Neither project, model,
   credential, nor API key participates in the identity.
2. Persist one current-state row per scope: state, suspension reason, safe
   category/code/status, suspension time, optional `eligible_after`,
   `manual_resume_required`, manual authorization marker, consecutive
   transient-probe count, row version/fencing sequence, and timestamps.
   Provider metadata is a bounded allowlisted projection only.
3. Add a small call-lease table keyed by a generated lease UUID and scope,
  recording `NORMAL`/`AUTO_PROBE`/`MANUAL_PROBE`, expiry, and fencing sequence. It contains no
   request text or secret. Unique constraints and foreign keys enforce one
   lease identity; indexes support live lease lookup/reclamation.
4. Add an append-only transition audit table for state transitions and manual
   resume authorizations: scope, previous/new state, fixed event/reason code,
   time, correlation/lease ID, and actor issuer/subject for operator events.
   Store a bounded operator reason. Do not persist provider bodies, user text,
   API keys, or credentials.
5. Create the singleton state lazily and transactionally (`insert-if-absent`,
   then lock/read) for the configured scope. Handle concurrent first use using
   the unique key, not an in-memory singleton. No project foreign key.

## 2. State transition and admission service

Implement one Core service with short transactional operations; no transaction
spans HTTP:

1. **Admission in `AVAILABLE`:** lock scope row, expire leases whose configured
   maximum call duration plus safety margin elapsed, create a `NORMAL` lease,
   commit, then allow the REST call.
2. **Admission in `SUSPENDED`:** deny without contacting the provider unless
   (a) a valid `eligible_after` has been reached or (b) an authorized
   `manual_resume` marker exists, and no prior normal lease remains live.
   Atomically create exactly one `PROBE` lease, set `PROBING`, consume the
   manual marker/eligibility, increment fencing sequence and commit.
3. **Admission in `PROBING`:** deny all other callers. A call lease token is
   required for any result update. Do not make a scheduled/synthetic provider
   call.
4. **Normal success:** release its lease. It must not change quota state; in
   particular, it cannot clear a suspension reported by a concurrent call.
5. **Quota failure:** atomically set/retain `SUSPENDED`, record safe bounded
   metadata and new suspension time, clear probe lease/recovery authorization,
   and set `eligible_after` only for valid bounded provider timing. A quota
   response from an automatic probe consumes one of the three automatic probes;
   once exhausted, require manual authorization even if the response supplied a
   Retry-After. A manual probe does not replenish the automatic-probe budget.
   Quota failure does not alter queue technical attempts.
6. **Probe success:** set `AVAILABLE` and clear current suspension/recovery
   fields only when the matching, current probe lease/fencing token owns the
   transition. Append an audit event and release lease. Record manual and
   automatic recovery distinctly.
7. **Probe transient failure:** release probe, return to `SUSPENDED`. Permit a
   later demand-driven probe only for reliable bounded retry timing. Count all
   automatic probes (quota and transient outcomes together) and permit no more
   than three in one suspension episode; after the limit or without trustworthy
   timing, set manual resume required.
8. **Probe permanent/auth/invalid-contract failure:** return to `SUSPENDED`,
   clear automatic eligibility, set manual resume required, retain only safe
   normalized diagnostics.
9. **Expired probe lease/process restart:** the next state operation reclaims
   the expired lease and returns `PROBING` to `SUSPENDED`; preserve the prior
   cause and require a new due/manual authorization. Never infer success.
10. Ensure that concurrent quota responses cannot overwrite a newer transition
    with `AVAILABLE`, and stale fencing tokens cannot update state. Normal
    calls already admitted before suspension may finish; do not claim remote
    cancellation.

Use `devlog.retrieval.embedding.quota.max-retry-after` with a 24-hour default.
The effective retry delay is `max(1 second, ceil(provider Retry-After))`.
Reject negative, non-finite, malformed, or greater-than-24-hour values; do not
clamp an over-window value. Count all automatic probes in one suspension
episode, allow at most three, and then require an authenticated manual
authorization. The minimum is one second because zero/sub-second provider
values must not permit an immediate retry loop. Derive lease expiry from the
configured embedding HTTP timeout (currently 30 seconds by default) plus a
10-second safety margin.

Retry timing validity is deterministic: category must be normalized quota (or
an explicitly supported reliable provider expiry), seconds must be finite and
between zero and 24 hours inclusive. A zero/sub-second delay is raised to one
second; negative/invalid/over-window values require manual resume. A due time
only permits one actual caller to test availability.

## 3. Shared outbound embedding boundary

1. Integrate admission immediately before the single Core outbound embedding
   boundary in `RestEmbeddingClient` (or a strictly single injected facade if
   that keeps transport concerns cleaner). Verify repository-wide that every
   production `EmbeddingClient` caller routes through this boundary.
2. Attach a lease token to the operation, perform the HTTP request only after
   admission commits, then release/update the lease in a new transaction.
3. On normalized quota errors, transition scope to suspended before returning a
   distinct quota-suspension result/exception. Do not parse raw provider
   messages for quota. Do not expose credentials, body, text or secret values.
4. If admission is denied, raise/return a dedicated Core outcome that never
   invokes REST. Do not misclassify it as a provider response or consume a
   technical attempt.
5. Preserve current timeouts, response validation, model/vector-space checks,
   provider selection and Python error normalization. No Python persistence or
   fallback.

## 4. Queue and generation integration

1. Add an explicit quota outcome branch in `RetrievalIndexingQueueProcessorDelegate`.
   Return affected document work to `PENDING`, clear `claimed_at`, record safe
   quota state/code, and preserve `attempts`.
2. Do not route quota-held work through the current generic three-attempt
   terminal path. Do not mark ADR coverage failed/incomplete solely because the
   scope is suspended. Existing non-quota failures retain current behavior.
3. Keep inventory-only jobs independent of provider availability; any generated
   embedding document jobs remain pending. Do not delete, invalidate, or
   overwrite existing vectors due to suspension.
4. Preserve atomic queue claims, five-minute claim recovery (or an explicitly
   required lease adjustment), source revision/generation guards, idempotency,
   manifests and `finalizeCoverage` completeness checks.
5. A query denied by the shared gate remains a semantic-channel miss; verify
   both query paths continue through lexical retrieval. No other provider is
   selected.

## 5. Manual status and resume

1. Add a small global operator controller/service, independent of any project
   path, for current scope status and explicit resume authorization. Proposed
   routes:
   - `GET /api/v1/admin/retrieval/embedding-quota-suspension`
   - `POST /api/v1/admin/retrieval/embedding-quota-suspension/resume`
2. Resolve the principal with the existing
   `AuthenticatedPrincipalResolver`; require `PrincipalKind.HUMAN` and the
   existing OIDC Resource Server's standard
   `SCOPE_devlog.retrieval.quota.resume` JWT authority. Do not treat
   authentication alone or project ownership as global authority. The scope
   must be provisioned by the identity provider; do not change operational
   identity-provider configuration in this Story.
3. Require a fixed, bounded reason code from `EmbeddingQuotaResumeReason`.
   Persist actor, time and event. Resume only
   sets the one-shot manual marker; the next legitimate embedding admission
   owns `PROBING`. The endpoint itself never calls AI Engine.
4. Use a compare-and-set/row-lock transition to reject resume when not
   suspended, already authorized, or another probe is active. Return safe
   status/deadline/manual-required data; never return secrets or raw provider
   metadata.
5. Access requires the identity provider to grant the dedicated
   `devlog.retrieval.quota.resume` JWT scope to an authenticated human. Do not
   change identity-provider configuration, production secrets, flags, or
   runtime settings as part of implementation.

## 6. Tests

Use mocked `EmbeddingClient` transports and PostgreSQL-backed persistence tests
for locking/migration behavior; never use a real provider.

- State unit tests for category mapping, retry timing validation, all states,
  valid/invalid transitions, and safe metadata projection.
- Persistence/restart tests proving scope state and audit survive service
  reconstruction and a database transaction boundary.
- Concurrency tests with independent service instances/transactions proving
  one probe, competing denied calls, normal in-flight completion, stale fencing
  rejection, and no transaction held during blocked HTTP.
- Probe tests for success, quota again, transient with/without valid timing,
  three-probe bound, permanent/auth/contract error, and process interruption /
  expired-lease recovery.
- Queue tests proving quota retains `PENDING`, claim is cleared, attempts stay
  unchanged, vectors remain, and coverage does not falsely complete or fail.
  Preserve existing non-quota retry and stale-generation tests.
- Caller-path tests for ADR document indexing, any other production indexing
  call site found during implementation, ordinary semantic query, and ADR
  semantic query. During suspension they assert zero provider calls; query paths
  assert lexical continuation.
- Admin tests for authentication, dedicated-scope deny/allow, reason-code
  validation, audit attribution, state conflicts, and
  that resume authorization itself makes zero embedding calls.
- Migration tests and `git diff --check`.
- Run focused Backend tests for changed modules first. Do not run a new general
  Backend stabilization campaign under this Story. Record the existing full
  Backend status exactly as not validated (3 failures/50 errors; causes
  unproven). Global validation is a separate prerequisite to operational
  semantic retrieval.

## 7. Rollout and scope constraints

- Keep all semantic and indexing flags disabled by default and unchanged.
- No live Gemini/API key, provider call, embedding, ingestion, billing change,
  operational configuration edit, deployment, push, or merge.
- Do not implement vector-space isolation, chunking, general retry redesign, or
  Story 0264/0265 fixes.
- Do not claim overall Backend validation or operational readiness.

## Dependencies and architectural decision

Reuse ADR-080 D3/D4/D7, Stories 0262/0263/0266 and the current V87/V98 queue
contracts. No new ADR is needed: the plan preserves Java Core authority,
stateless AI Engine behavior, and lexical degradation. A material conflict with
those boundaries discovered during implementation is a stop-and-escalate
condition.
