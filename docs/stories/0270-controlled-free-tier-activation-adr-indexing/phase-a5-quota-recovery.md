# Story 0270 — Phase A5: Agent-Drivable Quota Recovery (options B + C)

**ACCEPTED 2026-12-02** (owner chose options B + C; design validated and implementation accepted: A5-D1–D3, A5-P1–P4).


## Incident (Phase B indexing run, generation `a41fcf45…`)

- Indexing started through MCP at `4535cbe3`. **58 of 85 ADRs** were indexed;
  27 are pending, with 0 failures.
- At 2026-12-01T23:22:38Z, Gemini returned **HTTP 429 `RESOURCE_EXHAUSTED`**.
  The calls ran at about 2 per second (about 0.5 s each), so the per-minute
  free-tier limit was most likely exceeded, not the daily one. This cannot be
  confirmed, because the Google error body is not logged.
- Story 0267 behaved as designed: the scope was `SUSPENDED`, the jobs were
  retained `PENDING` without consuming attempts, and no further call was made.
- The scope shows `eligibleAfter: null` and **`manualResumeRequired: true`**.
  The Gemini adapter (`_provider_http_error`) reads only the HTTP
  `Retry-After` header. Google states the delay in the 429 body instead
  (`error.details[]` → `google.rpc.RetryInfo.retryDelay`, for example
  `"33s"`). Without a delay, Story 0267 requires a manual recovery.
- A manual recovery is residual gap **G5-b**. Both
  `EmbeddingQuotaScopeController.requireOperator` (`HUMAN` plus the
  `SCOPE_devlog.retrieval.quota.resume` authority) and
  `EmbeddingQuotaScopeService.authorizeManualResume` (rejects any
  non-`HUMAN`) refuse the configured MCP agent. **The run cannot continue
  without a human.**

## Design (proposed)

### A5-D1 (option B) — Read Google's retry delay from the 429 body

In `gemini_embeddings._provider_http_error`, when `Retry-After` is absent or
invalid, take the first `error.details[]` entry whose `@type` ends with
`google.rpc.RetryInfo`. Parse its `retryDelay`, a protobuf JSON Duration
(`"<seconds>[.<fraction>]s"`). Accept a finite value within `[0, 86400]` as
`retry_after_seconds`. The header still takes precedence. Anything malformed
or out of range stays `None` (today's behaviour). Core's existing Story 0267
policy then applies unchanged: a sub-second delay becomes 1 s, and the
suspension is automatic with at most 3 probes.

### A5-D2 (option C) — The configured MCP agent may authorize the single manual probe

The configured, non-delegated `AI_AGENT`
(`devlog.security.mcp.agent-principal-id`) may call
`POST /api/v1/admin/retrieval/embedding-quota-suspension/resume` **only when
the opt-in flag `devlog.retrieval.embedding.quota.agent-resume-enabled`**
(default `false`) is on.

- The controller allows a human operator, as today, or the configured agent
  when the flag is on.
- The service accepts that agent under the same flag. Every other rule is
  unchanged: one exclusive probe per authorization, a valid reason, a scope in
  a resumable state, and the audit record (the principal id and source are
  stored).
- The human gate is the MCP **tool-call approval** of `resume_embedding_quota`,
  as for `start_adr_indexing`.
- The flag is enabled only in the local Phase B overlay. Compose and
  application defaults stay `false`.

This revises decision A3b-P3 and closes **G5-b** when the flag is on.

### A5-D3 — Pacing still not added (D7 kept)

Pacing is reconsidered only if 429 responses recur once A5-D1 provides
automatic recovery.

## Acceptance criteria

1. **B:**
   - a 429 body with `RetryInfo.retryDelay = "33s"` yields
     `retry_after_seconds = 33`, and `"0.5s"` yields 0.5;
   - the `Retry-After` header wins over the body;
   - malformed, negative or `> 86400` values, or a missing `RetryInfo`, yield
     `None`;
   - non-429 errors are unchanged;
   - the Core side covers a 429 with a delay leading to `eligibleAfter` set and
     automatic probes, with no manual resume needed.
2. **C:**
   - the configured agent with the flag on is allowed (an audited, single
     exclusive probe);
   - with the flag off it is refused (403), and the service also refuses it;
   - an unknown agent, a delegated agent or a human without the authority is
     refused;
   - the human operator's path is unchanged;
   - the MCP tool description states the opt-in agent path.
3. Defaults: `agent-resume-enabled` is `false` in `application.properties`
   and Compose, and `ComposeRetrievalDefaultsTest` is extended.
4. Live: after the agent redeploys the AI Engine, the backend and the MCP jar,
   `resume_embedding_quota(OPERATOR_REVIEWED)` through MCP (tool-call approval)
   authorizes the probe. The 27 pending ADRs then complete, and coverage
   becomes `COMPLETE`.
5. The full Backend, MCP, AI Engine and `tools/devlog_mcp` suites stay green.

## Decision points

- **A5-P1:** treat this as Story 0270 Phase A5. *Recommended.*
- **A5-P2:** make the agent resume an opt-in flag that defaults to off and is
  enabled only in the Phase B overlay. *Recommended:* the safety override is
  never on by default.
- **A5-P3:** the `Retry-After` header takes precedence over the body
  `RetryInfo`. *Recommended.*
- **A5-P4:** still no client-side pacing (D7). Revisit only if 429 responses
  recur. *Recommended.*

## Implementation and validation record (2026-12-02)

**Phase A5 was accepted on 2026-12-02 by the human project owner.** The Phase
B run stays paused (`SUSPENDED`, 58 of 85 ADRs indexed, 27 pending) until the
agent redeploys and performs AC4.

Implemented as designed (A5-D1–D3, A5-P1–P4):

- **B (AI Engine).** `gemini_embeddings._body_retry_delay` reads the first
  `google.rpc.RetryInfo.retryDelay` (`"<s>[.<frac>]s"`, within `[0, 86400]`) from
  the 429 body when `Retry-After` is absent or invalid. The header wins.
  Anything malformed or out of range stays `None`.
- **C (backend).**
  - `CoreProjectAuthorizationService.isConfiguredAgent`.
  - `EmbeddingQuotaScopeController.resume` allows the configured,
    non-delegated agent only when
    `devlog.retrieval.embedding.quota.agent-resume-enabled` is on.
  - `EmbeddingQuotaScopeService.authorizeManualResume(principal, reason,
    configuredAgentAllowed)` keeps its defense in depth, and records
    `AGENT_REQUEST` in the audit event. The human operator path is unchanged:
    same method, same rules.
- **Defaults.** The property and the Compose variable
  `RETRIEVAL_EMBEDDING_QUOTA_AGENT_RESUME_ENABLED` both default to `false`;
  `ComposeRetrievalDefaultsTest` is extended.
- **MCP.** The `resume_embedding_quota` description states the opt-in agent
  path.

Tests:

| Criterion | Test |
|---|---|
| AC1 (B) | `test_gemini_embeddings.py`: 13 new cases. `"33s"`, `"0.5s"`, `"0s"` and `"86400s"` are parsed; the header wins; an invalid header falls back to the body; `-5s`, `86401s`, `33`, `abc`, `1.2.3s`, numbers, `None`, an empty value and a missing `RetryInfo` give `None`. The Core-side automatic probes with a delay are covered by the existing Story 0267 tests. |
| AC2 (C) | `EmbeddingQuotaScopeServiceTest.configuredAgentMayAuthorizeTheSingleProbeOnlyWhenAllowed`: refused without the opt-in and for a delegated agent; allowed with the opt-in (a single exclusive probe, then `AVAILABLE`); audit `AGENT_REQUEST`. |
| AC2 (C) | `EmbeddingQuotaScopeControllerWebMvcTest` (2 new tests): opted-in agent 202, not opted-in 403; unknown or delegated agent 403. The human tests are unchanged and green. |
| AC3 | `ComposeRetrievalDefaultsTest`: the new variable defaults to `false`. |

Full suites:

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,223 tests,
  0 failures, 0 errors, 2 skipped**; JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **186 tests,
  0 failures**; coverage checks met.
- AI Engine `python -m pytest -q`: **1,113 passed**.

Not validated: **AC4, the live recovery.** After merge, the agent redeploys
the AI Engine (B), the backend (C, with the opt-in enabled in the local
Phase B overlay) and the MCP jar. It then calls `resume_embedding_quota`
through MCP (tool-call approval) and monitors until the coverage is
`COMPLETE`.
