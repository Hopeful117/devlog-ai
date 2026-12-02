# Story 0270 — Controlled Free-Tier Activation and ADR Indexing

## Status and workflow record

**ACCEPTED — 2026-12-02 by the human project owner.** Phase A was accepted on
2026-12-01, together with its fixes (Phases A2, A3, A3b, A4 and A5). Phase B
was executed under the signed Activation Decision Record and accepted on
2026-12-02. All acceptance criteria AC1–AC12 are met; the evidence is in
`phase-b-execution-plan.md` §9–§11. Operational state at acceptance: 85 ADRs
indexed (244 chunks, generation `2e69afe4…`, revision `e38e7163`), ADR
semantic retrieval on, project-wide semantic retrieval off, Free tier with no
billing (owner-attested).

Residual gaps carried forward: G6 (DevLog record correction API), G7
(credential provisioning), G8 (billing verification by a human), G9 (runtime
flags need a redeploy), G10 (the Story Agent defaults to the baseline
analysis revision, so ADR semantic retrieval stays silently off unless the
revision is pinned or the baseline is refreshed), and the `tools/devlog_mcp`
tests are not in CI. Acceptance does not authorize push or merge.

*Earlier status, kept for the record:* PHASE A ACCEPTED — 2026-12-01 by the
human project owner. PHASE B (ACTIVATION) NOT AUTHORIZED. Story remains
`IN_PROGRESS` until Phase B is executed and accepted, or explicitly closed by
the human.

Prepared on 2026-12-01 from `origin/main` at
`ddd1745f` (PR #259 merged, which includes the accepted Stories 0268 and 0269).
Repository Story number `0270` was free in the canonical DevLog registry. It is
now registered in DevLog as `REGISTERED` with UUID
`0d8d06f4-876f-42fc-a1e6-0bba34a6bd6d`.

On 2026-12-01 the human reviewer validated the design (D1–D7), the
Implementation Plan and decision points P1–P7. That authorizes **Phase A
only**. Phase B still requires the completed Activation Decision Record and a
separate explicit authorization.

**Canonical record discrepancy.** DevLog records the base commit as
`ddd1745f0cd2fc0bd6c6c1f8b6e4b36e6b0b2c7d`. That value was entered
incorrectly by the agent and does not exist in the repository. The real base
commit is `ddd1745fd65696df93202175631539bc72be220f`. DevLog rejected a
correcting transition and exposes no correction API.

**Corrected on 2026-12-01**, with the owner's explicit authorization (decision
R4: "Direct SQL fix (1 row)"). A single guarded transaction ran on the
operational `engineering_stories` table. It required `id`, story number 270,
status `IN_PROGRESS` and the wrong value, and aborted unless exactly one row
matched. The update changed only `base_commit`, from
`ddd1745f0cd2fc0bd6c6c1f8b6e4b36e6b0b2c7d` to
`ddd1745fd65696df93202175631539bc72be220f`; `updated_at` was not changed.
`resolve_engineering_story` confirms the corrected value. To revert, run the
same guarded statement with the values swapped.

Linked to the
[Semantic Retrieval Provider Integration Epic](../../epics/semantic-retrieval-provider-integration/epic.md)
as roadmap item 5.

Supporting artifacts:

- [Repository Analysis](repository-analysis.md)
- [Implementation Plan](implementation-plan.md) (includes the operational
  runbook)
- [Activation Decision Record](activation-decision-record.md) (to be completed
  by the human owner)
- [Phase A2 — Project-Wide Indexing Gate](phase-a2-project-wide-indexing-gate.md)
  (accepted 2026-12-01; closes the gap found during the halted Phase B run)
- [Phase A3 — Agent-Drivable ADR Activation](phase-a3-agent-drivable-activation.md)
  (accepted 2026-12-01; MCP tools replace every owner-token and SQL step)
- [Phase A4 — Agent-Drivable MCP Server Deployment](phase-a4-mcp-hot-reload.md)
  (accepted 2026-12-01; jar hot reload, client refresh, rollback, deploy command)
- [Phase A3b — Agent Authorization for ADR Activation](phase-a3b-agent-authorization.md)
  (accepted 2026-12-02; the configured MCP agent may read and trigger; quota resume stays human, gap G5-b)
- [Phase A5 — Agent-Drivable Quota Recovery](phase-a5-quota-recovery.md)
  (accepted 2026-12-02; Google RetryInfo parsing, opt-in agent quota resume; closes G5-b when enabled)
- [Phase B Execution Plan](phase-b-execution-plan.md) (prepared 2026-12-01 from
  a read-only inspection of the operational stack; not executed)

## Goal

Make Gemini-backed ADR indexing and retrieval safe to switch on **for internal
use, at no cost, and with explicit human control**. Then, and only after a
separate human authorization, perform that activation once and record the
evidence.

The Epic's invariant 7 still holds: application configuration cannot
guarantee zero charges and does not settle Google's terms. Those are human
facts, recorded in the Activation Decision Record. This Story makes the
application refuse to activate unless its own checks pass, and makes every
step observable and reversible.

## Problem statement (verified on `ddd1745f` and on Google's public pages)

1. **The project-wide channel would activate along with ADRs.**
   `docker-compose.yml` defaults `RETRIEVAL_SEMANTIC_ENABLED` to **`true`**. It
   is inert today only because the vector space is unconfigured (Story 0268).
   Configuring the Gemini space for ADRs would also start query embeddings for
   Insights, Stories and Decisions on every context request. That is outside
   this Epic's ADR-only scope, and it spends free quota.
2. **Activation is not configurable through Compose.** The backend service
   does not receive `RETRIEVAL_EMBEDDING_MODEL`, `RETRIEVAL_EMBEDDING_SPACE_*`,
   the quota scope variables or the chunk budgets. The backend default model
   (`text-embedding-3-small`) is rejected by the Gemini adapter.
3. **Core cannot check the AI Engine's embedding configuration without
   calling the provider.** A mismatch (wrong provider, missing key, wrong
   profile) is discovered only by a real call.
4. **Google's free-tier data terms** (effective 2026-03-23, read on 2026-12-01):
   - Unpaid-service content may be used to improve Google products and may be
     read by human reviewers.
   - Google says not to submit sensitive, confidential or personal
     information.
   - `gemini-embedding-2` text input is free on the free tier, and the pricing
     page marks free-tier content as "used to improve our products".
   - Access is paid only through a Cloud project with an **active billing
     account**. With billing set up, AI Studio upgrades the tier automatically.
   - Limits apply per project, and the daily quota resets at midnight Pacific
     time. The exact free-tier embedding limits are not published on the page
     that was read.
   - A clause restricts unpaid services when API clients are made available to
     users in the EEA, Switzerland or the UK. How it applies to internal use is
     a human question.
   Both **ADR chunks and the Story Agent's query text** would be sent to Google.
5. Nothing checks ADR or query text for secrets or personal data before it
   leaves the system. The current corpus is clean (no email addresses, no
   key-like tokens), but future ADRs are not checked.

## Design decisions (proposed — require human validation)

### D1 — Two phases, two separate authorizations

- **Phase A — guardrails (code).** D2–D7 below. This phase makes no provider
  call, changes no default to "on", and applies no operational migration. The
  normal Story gates apply.
- **Phase B — operational activation.** This phase runs only after Phase A is
  accepted, the [Activation Decision Record](activation-decision-record.md) is
  completed and signed by the human owner, **and** a separate explicit
  authorization is given for that run. It follows the runbook (Implementation
  Plan §7), records its evidence in this Story, and can be rolled back. An
  agent never infers Phase B authorization from Phase A acceptance.

### D2 — The ADR-only scope is enforced, not assumed

- The Compose default for `RETRIEVAL_SEMANTIC_ENABLED` becomes `false`. This
  changes nothing today, because the channel is inert.
- Readiness (D5) reports `BLOCKED` while the project-wide semantic channel is
  enabled together with a configured vector space.

### D3 — Explicit, inert activation wiring

The backend Compose service receives the following, all with empty or disabled
defaults:

- `RETRIEVAL_EMBEDDING_MODEL`
- `RETRIEVAL_EMBEDDING_SPACE_PROVIDER`, `RETRIEVAL_EMBEDDING_SPACE_RESOLVED_MODEL`,
  `RETRIEVAL_EMBEDDING_SPACE_PROFILE`
- `RETRIEVAL_EMBEDDING_QUOTA_PROVIDER`, `RETRIEVAL_EMBEDDING_QUOTA_SCOPE`
- `RETRIEVAL_ADR_MAX_*`

`.env.example` documents the Gemini values. It contains no secrets and no
"on" defaults.

### D4 — AI Engine configuration descriptor (no provider call)

`GET /api/v1/embeddings/configuration` returns:

- `configured_provider`
- the supported requested model, resolved model, dimensions and
  `vector_space_profile`
- `credential_configured` (a boolean)

It never returns the key and never calls the provider. The AI Engine stays
repository-blind; this is technical metadata only.

### D5 — Core activation readiness (read-only, owner-only)

`GET /api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/readiness`
returns `READY` or `BLOCKED`, with each check's result:

1. Core's expected vector space is configured.
2. It equals the AI Engine descriptor (provider, resolved model, dimensions,
   profile), and the credential is configured.
3. The backend requested model is the one the AI Engine supports.
4. The project-wide semantic channel is disabled (D2).
5. The quota scope is `AVAILABLE` and its provider label matches the space
   provider.
6. The 0269 dry-run plan is within budget, and the planned provider calls are
   reported.
7. The content guard (D6) finds nothing in the planned chunks.
8. The ADR indexing flags are reported, but do not block.

Readiness makes **no embedding call**: it reads the descriptor (D4), the
database and the pinned Git blobs. It is informative; the hard guards are D2,
D6, the 0269 budgets and the 0268 identity checks.

### D6 — Deterministic content guard before data leaves the system

A Core `OutboundEmbeddingContentGuard` checks every text before embedding. It
uses a fixed, versioned pattern set (`content-guard-v1`):

- email addresses
- PEM private keys
- common API-key and token shapes (`sk-…`, `AIza…`, `ghp_…`, `xox…-`, JWTs)
- AWS access-key IDs
- `password|secret|token = <value>` assignments

What happens on a match:

- **Indexing:** a hit in any planned chunk makes the generation `INCOMPLETE` /
  `CONTENT_GUARD_BLOCKED` **before queuing**. No call is made. The source path
  and pattern name are reported, never the matched text.
- **Query:** a hit in the question skips the semantic channel for that
  request. Lexical retrieval continues, and the event is logged without the
  text.

The guard is deliberately conservative. A false positive blocks, and is
resolved by editing the ADR or changing the guard version through review. It
is a technical safety net, not a data-classification guarantee.

### D7 — No new pacing; rely on 0267 and 0269 budgets

Free-tier 429 responses are handled by the Story 0267 suspension. The total
number of calls is bounded by the Story 0269 budgets: 244 chunks for the
current corpus, against a budget of 400. No client-side pacing is added. The
human records the project's actual free-tier limits in the Decision Record
before activation.

## Requirements (Phase A)

1. Change the Compose default for `RETRIEVAL_SEMANTIC_ENABLED` to `false`, and
   add the D3 wiring with inert defaults. Update `.env.example` (no secrets).
2. Add the AI Engine descriptor endpoint (D4), with tests showing it makes no
   provider call and leaks no secret.
3. Add the Core readiness endpoint (D5): owner-only, read-only, no
   `EmbeddingClient` call.
4. Add the content guard (D6) on the indexing plan and on query embedding,
   reporting pattern names and paths only.
5. Add no proactive pacing, change no "on" default, make no provider call and
   apply no operational migration.

## Acceptance Criteria

### Phase A (technical)

1. With Compose defaults, the project-wide semantic channel is disabled, and
   every new retrieval variable is empty or false.
2. The descriptor returns provider, models, dimensions, profile and the
   credential boolean, for `gemini`, `openai` and unconfigured setups. The key
   never appears, and no provider HTTP request is made (mocked transport
   asserts zero requests).
3. Readiness returns `BLOCKED`, naming the failing check, for each of:
   - the vector space is unconfigured
   - the AI Engine descriptor does not match the space
   - the credential is missing
   - the requested model is wrong
   - the project-wide channel is enabled
   - the quota scope is suspended
   - the plan is over budget
   - the content guard has a hit
4. Readiness returns `READY` when all checks pass. It requires project
   ownership and makes zero `EmbeddingClient` calls.
5. A content-guard hit in any chunk yields `INCOMPLETE` /
   `CONTENT_GUARD_BLOCKED` with zero queued document jobs. A hit in a query
   skips the semantic channel and keeps lexical retrieval. Neither case logs or
   returns the matched text.
6. The guard has golden tests per pattern, a negative corpus, and a check that
   the real `docs/decisions` corpus passes.
7. The existing Backend, MCP and AI Engine suites stay green. No real provider
   call, operational migration or flag activation occurs.

### Phase B (operational — only with a separate explicit authorization)

8. The Activation Decision Record is completed and signed before any step.
9. Readiness is `READY`, and the dry-run plan is recorded (chunks, provider
   calls, digest) before indexing.
10. The authorized indexing run reaches coverage `COMPLETE` for the `devlog-ai`
    source within the plan's provider calls. The quota state is recorded. No
    paid tier or billing appears, as attested by the human from the Google
    console after the run.
11. With `RETRIEVAL_ADR_SEMANTIC_ENABLED=true`, one recorded context request
    returns semantic ADR candidates fused with lexical ones. The project-wide
    channel stays off.
12. The rollback procedure is documented, and it is exercised or at least
    dry-run verified (flags off → semantic ADR channel empty, lexical intact,
    projection preserved).

## Out of scope

- Functional retrieval-quality evaluation (Epic item 6).
- Enabling the project-wide channel (Insights, Stories, Decisions) or indexing
  beyond ADRs.
- Paid tier, billing, or any automatic provider fallback.
- Legal interpretation of Google's terms. The human owner decides, in the
  Decision Record.
- Proactive rate pacing (D7), and changes to quota or retry policy.

## Governing decisions

- ADR-006, ADR-067 and ADR-080 (D4, D5, D7, D13, D14).
- Epic invariants 6 and 7: no Story alone authorizes a live call or a billing
  change, and Free Tier activation is a separate approval gate.
- Stories 0266 (provider contract), 0267 (quota suspension), 0268 (space
  identity) and 0269 (chunking, budgets, dry run).
- No ADR amendment is proposed for Phase A (decision point P6).

## Phase A implementation and validation record (2026-12-01)

The human project owner accepted Phase A on 2026-12-01, after reviewing this
record. Acceptance of Phase A does not authorize Phase B, a provider call,
indexing, flag activation, an operational migration, push or merge.

Implemented as planned (D2–D7, P1–P7):

- **Compose and env (D2/D3):** `RETRIEVAL_SEMANTIC_ENABLED` now defaults to
  `false`. The backend receives the model, vector-space, quota and budget
  variables, all with inert defaults. `.env.example` has a fully commented
  Gemini block with no secrets.
- **AI Engine descriptor (D4):** `GET /api/v1/embeddings/configuration`
  (`app/services/embedding_configuration.py`) is computed from settings and
  constants only. No provider is constructed and no request is made.
- **Content guard (D6):** `retrieval/guard/OutboundEmbeddingContentGuard`
  (`content-guard-v1`) has 9 patterns. Findings carry the pattern name and
  offset only. It is applied:
  - in `AdrChunkPlanner`: verdict `CONTENT_GUARD_BLOCKED`, evaluated before the
    budgets, so the generation is `INCOMPLETE` with zero queued jobs
  - in both collector query paths: the semantic channel is skipped, and only
    pattern names are logged
- **Readiness (D5):** `retrieval/activation/*` provides
  `GET …/retrieval/adr/readiness`. It runs 9 blocking checks and 1
  informative one (flags), and has no `EmbeddingClient` dependency.
  `AdrIndexingAdminService.resolveTarget` gains a variant that skips the admin
  trigger gate, while ownership, source and revision stay mandatory.
  `AdrIndexingPlanService.planFor` is reused for the plan.

Implementation-level decisions:

- **Separate credential check:** readiness reports credential presence apart
  from the space match, so a missing key is named explicitly.
- **OpenAI descriptor:** it declares no resolved model, because that is only
  known from a provider response. Readiness therefore blocks an OpenAI space.
  This is acceptable because the Epic targets Gemini.
- **Guard before budgets:** the content guard is evaluated before the budgets.
  A guarded plan reports no budget verdict.

Validation (mocked or local only; no provider call):

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,201 tests,
  0 failures, 0 errors, 2 skipped**; JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **179 tests, 0 failures**.
- AI Engine `python -m pytest -q`: **1,098 passed**. The descriptor tests
  refuse provider construction and any non-test network request.
- The real `docs/decisions` corpus passes the content guard.
- Compose defaults are asserted by `ComposeRetrievalDefaultsTest`.
- Frontend: not run; no frontend file changed.

Not validated:

- Readiness against a live AI Engine with a Gemini key: that is Phase B.
- The content guard detects shapes, not meaning. Confidential prose is not
  detectable; Decision Record Q2 covers it.
- The DevLog canonical base commit is wrong (see the status record); a human
  correction is required.
