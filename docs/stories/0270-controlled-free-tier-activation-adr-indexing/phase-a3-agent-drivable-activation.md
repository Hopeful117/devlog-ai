# Story 0270 — Phase A3: Agent-Drivable ADR Activation (gap fix design)

**ACCEPTED 2026-12-01** (design validated and implementation accepted: A3-D1–D4, A3-P1–P3). This was prepared on
2026-12-01, while the resumed Phase B run was paused at Stage 1 readiness.

## Project rule

The owner stated on 2026-12-01 that **every DevLog procedure must be fully
drivable by an agent**. Any step that needs a human to act is a gap to correct,
not a runbook step. Human *decisions* (approval, authorization, acceptance)
stay human, but they are expressed through agent-driven flows: MCP tool-call
confirmation or an explicit chat approval. Secrets remain a hard boundary: an
agent never reads, types or transmits a credential.

## Gap inventory (Semantic Retrieval Epic, Stories 0266–0270)

| # | Human-dependent step | Where it appeared | Resolution |
|---|---|---|---|
| G1 | Activation readiness requires the owner's token (`curl` + `$TOKEN`) | Phase B Stage 1.6 | **A3** — MCP tool |
| G2 | Dry-run indexing plan requires the owner's token | Phase B Stage 2.2 | **A3** — MCP tool |
| G3 | Starting ADR indexing (`POST …/adr/backfill`) requires the owner's token | Phase B Stage 2.3 | **A3** — MCP tool with tool-call confirmation |
| G4 | Monitoring coverage, queue and quota was only possible through direct SQL on the operational database (it bypasses the application) | Phase B Stage 2.4 | **A3** — new owner-only status endpoint + MCP tool |
| G5 | Manual quota resume (Story 0267) is REST-only: human principal plus operator authority | Recovery path | **A3** — MCP tool with tool-call confirmation; the backend keeps enforcing the operator authority |
| G6 | Correcting a DevLog Story record (base commit) has no API; it was done by a guarded SQL update | R4 | Out of A3: a separate governance Story (an audited `correct_story_record` capability) |
| G7 | The Gemini key had to be pasted into `.env` by the human | Phase B key | **Boundary, not removable by design.** A future improvement is provisioning through the existing AI credential store (encrypted), triggered by an agent without seeing the value. Separate Story. |
| G8 | Billing and tier verification is done by the human in the Google console | Decision Record Q1, after-check | Out of A3: requires a read-only Cloud Billing integration. Separate Story; remains a human attestation until then. |
| G9 | Flag changes need an env edit and a redeploy (agent-run, through local wrapper scripts outside the repository) | Stages 2–3 | Agent-drivable today, but not productized. Runtime-toggleable retrieval flags are a separate Story. |
| G10 | Decision Record answers and run authorization | B1, R7 | **Human decisions: compliant.** Collected through structured chat questions and transcribed. |

A3 closes G1–G5, which are everything Phase B still needs. G6–G9 are recorded
as follow-ups, and G10 already complies.

## Design (proposed)

### A3-D1 — MCP tools forward the caller's own token (existing pattern)

The new tools follow `EngineeringStoryManagementTool`:

- `ResourceSupport.requireProjectId` resolves the project.
- `McpAuthenticatedPrincipalProvider` supplies the caller's bearer token.
- `DevlogAdminClient` makes a declarative `@GetExchange` / `@PostExchange` call
  to the existing backend endpoint.

Backend authorization (project ownership, admin-trigger gate, quota operator
authority) is enforced **unchanged** by the backend. The MCP server adds no
privilege and holds no new secret.

### A3-D2 — Tools

| Tool | Backend call | Mutating | Gate |
|---|---|---|---|
| `get_adr_indexing_readiness(projectSlug, sourceId?)` | `GET /projects/{p}/sources/{s}/retrieval/adr/readiness` | no | owner |
| `plan_adr_indexing(projectSlug, sourceId?)` | `GET …/retrieval/adr/plan` | no | owner + admin trigger |
| `start_adr_indexing(projectSlug, sourceId?)` | `POST …/retrieval/adr/backfill` | **yes** | owner + admin trigger + **tool-call confirmation** |
| `get_adr_indexing_status(projectSlug, sourceId?)` | `GET …/retrieval/adr/status` (new, A3-D3) | no | owner |
| `resume_embedding_quota(reason)` | `POST /admin/retrieval/embedding-quota-suspension/resume` | **yes** | human principal + operator authority + **tool-call confirmation** |

When `sourceId` is omitted, the tool resolves the project's single active Git
source. If there is none, or more than one, it fails explicitly rather than
guessing.

### A3-D3 — Owner-only status endpoint (backend, read-only)

`GET /api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/status`
returns:

- the coverage: status, generation, target revision, chunker version, vector
  space, expected and indexed documents and chunks, planned provider calls,
  `last_error`
- the queue counts by status for the current generation
- the embedding quota scope: provider, scope, state, `eligibleAfter`,
  automatic probe attempts, `manualResumeRequired`

It makes no provider call and exposes no secret or content. It replaces the
direct SQL monitoring of Phase B.

### A3-D4 — Runbook becomes agent-only

The Phase B Execution Plan stages 1.6, 2.2, 2.3 and 2.4 use these tools. The
human only answers approval prompts (tool-call confirmation). The plan no
longer contains any `curl` with an owner token or any SQL monitoring step.

## Acceptance criteria

1. Each tool forwards the caller's bearer token, and unit tests assert the
   exact backend call. Backend 401, 403, 404 and 409 errors are mapped
   through `CoreCallPolicy`.
2. `start_adr_indexing` and `resume_embedding_quota` declare "Requires human
   approval (tool-call confirmation)" in their descriptions, like the
   existing mutating tools.
3. The status endpoint is owner-only, makes no `EmbeddingClient` call, and
   returns the fields in A3-D3. WebMvc tests cover owner, non-owner and
   unauthenticated callers, and a Postgres integration test covers the
   coverage, queue and quota assembly.
4. `sourceId` resolution: one active Git source is used; zero or several is an
   explicit error.
5. Nothing changes in backend authorization, flags, quota policy or provider
   calls.
6. The full Backend, MCP and AI Engine suites stay green.

## Decision points

- **A3-P1:** handle this as Story 0270 Phase A3, which is still
  `IN_PROGRESS`, rather than as a new Story. *Recommended:* it unblocks this
  Story's Phase B.
- **A3-P2:** include `resume_embedding_quota` (G5) now, rather than later.
  *Recommended:* the Phase B recovery path must also be agent-drivable.
- **A3-P3:** record G6–G9 as follow-up Stories, rather than fixing them in
  A3. *Recommended:* they are independent of Phase B.

## Operational state while A3 is prepared

The backend and AI Engine run `main-c5219d88`, with Gemini configured and
every ADR and semantic flag off. Project-wide indexing is gated (A2). There
are 0 leases, 0 vectors, 0 chunks and 0 pending queue entries. No embedding
call is possible until the ADR flags are enabled, which needs these tools
first.

## Implementation and validation record (2026-12-01)

**Phase A3 was accepted on 2026-12-01 by the human project owner.** The
acceptance does not authorize deployment or resuming Phase B; both need the
owner's go.

Implemented as designed (A3-D1–D4, A3-P1–P3):

- **Backend:**
  - `AdrIndexingAdminService.requireOwnedSource`: owner plus an eligible
    active Git source, without the admin-trigger gate. `resolveTarget` now
    shares the same source check.
  - `RetrievalIndexingQueueRepository.countByGeneration` (native query).
  - `retrieval/activation/AdrIndexingStatusService` and
    `AdrIndexingStatusResponse`.
  - `GET /api/v1/projects/{projectId}/sources/{sourceId}/retrieval/adr/status`
    in `AdrActivationReadinessController`.
  - No authorization, flag, quota or provider behaviour changed.
- **MCP:**
  - Five `DevlogAdminClient` declarative exchanges.
  - `tool/AdrIndexingActivationTool`, exposing `get_adr_indexing_readiness`,
    `plan_adr_indexing`, `start_adr_indexing`, `get_adr_indexing_status` and
    `resume_embedding_quota`.
  - Every tool forwards the caller's own bearer token. `sourceId` defaults
    through `ResourceSupport.requireActiveSourceId`: exactly one active source,
    otherwise an explicit error.
  - The two mutating tools declare "Requires human approval (tool-call
    confirmation)".
- **Runbook:** Phase B stages 1.6, 2.2, 2.3, 2.4 and 3.2 now use MCP tools only.
  The runbook contains no owner-token `curl` and no SQL monitoring.

Tests:

| Criterion | Test |
|---|---|
| AC1, AC2, AC4 | `AdrIndexingActivationToolTest` (7 tests): exact backend calls with the caller's token, default and explicit source, ambiguous or missing source, invalid `sourceId` and missing token rejected before any backend call, 409 mapped to an MCP error, resume reason validation, approval-gate wording on mutating tools only. |
| — | `ServerInfoResourceTest`: tool inventory updated. |
| AC3 | `AdrIndexingStatusServiceTest` (4 tests): assembly, no coverage, non-owner rejected before any read, no `EmbeddingClient` dependency. |
| AC3 | `AdrActivationReadinessControllerWebMvcTest` (2 new tests): status for the owner, unauthenticated, non-owner. |
| AC3 | `RetrievalDocumentPostgresIntegrationTest.countsQueueEntriesOfOneGenerationByStatus`. |

Full suites:

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,214 tests,
  0 failures, 0 errors, 2 skipped**; JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **186 tests,
  0 failures**; coverage checks met.
- AI Engine `python -m pytest -q`: **1,098 passed** (no change).

Not validated: no deployment. The operational backend and the locally used
MCP server do not include A3 yet, so the tools become available only after
merge and redeploy, which needs the owner's go.

**New gap found during A3 (G11).** The DevLog MCP server used by agents runs
locally from the main checkout's build
(`/home/ludo/workspace/devlog-ai/mcp-server/target/mcp-server-0.0.1-SNAPSHOT.jar`,
on an older detached HEAD). Deploying new MCP tools requires a rebuild, a
process restart and an MCP client reconnection. No agent-drivable path for
that sequence exists yet. It must be addressed when A3 is deployed, not
worked around by hand.

