# Story 0270 — Phase A3b: Agent Authorization for ADR Activation (design fix)

**ACCEPTED 2026-12-02** (design validated and implementation accepted: A3b-D1–D5, A3b-P1–P4). This was prepared on
2026-12-01, after the first live call of a Phase A3 tool failed.

## Defect (found live, after Phase A4 made the tools available)

`get_adr_indexing_readiness`, called through MCP, returned **HTTP 404**.

The ADR activation endpoints (readiness, plan, backfill, and the A3 status
endpoint) authorize through `AdrIndexingAdminService` →
`CoreProjectAuthorizationService.isProjectOwner`. That check requires a
**`HUMAN`** principal holding `PROJECT_OWNER`. The DevLog MCP server calls the
backend as the configured **`AI_AGENT`** principal: the client-credentials
actor resolved to `devlog.security.mcp.agent-principal-id`, limited to
`devlog.security.mcp.agent-projects`. That principal is accepted by
`isAuthorized`, but **never** by `isProjectOwner`, so no agent can pass.

**Root cause in the A3 design:** A3-D1 assumed that the MCP caller is the
project owner, as with the Story management tools. In fact those tools
perform no project check beyond authentication. The A3 tests mocked the
backend, so the real authorization model was never exercised.

## Existing authorization models (repository evidence)

| Model | How it works | Used by | Agent-drivable? |
|---|---|---|---|
| Authenticated only | any authenticated principal | Story register, start and complete (MCP tools with tool-call confirmation) | yes |
| `isAuthorized(principal, project, scope)` | owner or reader membership; the configured **AI_AGENT** for `agent-projects`; delegated principals by grant scope | MCP observability read endpoints | yes |
| `isProjectOwner` | `HUMAN` plus `PROJECT_OWNER` only | ADR activation admin endpoints | **no** |
| Delegation grant (`X-DevLog-Delegation`) | a human issues a grant (`POST /api/v1/mcp/delegations`, closed scope list, TTL ≤ 24 h); the agent then acts as that human | engineering context and Story Agent scopes | grant issuance is a manual REST or UI call |
| Quota operator (`requireOperator`) | `HUMAN` plus the quota-resume authority | `POST …/embedding-quota-suspension/resume` | **no** |

## Design (proposed)

### A3b-D1 — Read-only ADR endpoints accept the authorized MCP agent

Readiness, plan and status require
`isProjectOwner(principal) || isAuthorized(principal, projectId, "ADR_INDEXING_READ")`.
The configured agent passes the second check only for the projects listed in
`agent-projects`; readers and delegated principals pass under the existing
rules. No provider call and no secret are involved.

### A3b-D2 — Backfill (`start_adr_indexing`) accepts the configured MCP agent

The rule is
`isProjectOwner(principal) || (principal is the configured AI_AGENT && project ∈ agent-projects)`.
Readers do **not** gain the right to trigger indexing. The human gate is the
MCP **tool-call approval**, exactly as for the existing mutating Story tools.
The other safeguards are unchanged:

- `adr-indexing.enabled` and `admin-trigger-enabled` (operational switches)
- the 0269 budgets checked before queuing
- the 0270 content guard
- the A2 project-wide gate
- the 0268 vector-space identity

### A3b-D3 — Quota manual resume stays human-operator only

`resume_embedding_quota` keeps `requireOperator`. Automatic probes (Story 0267)
cover normal recovery, and a manual resume is a safety override. This is
**recorded as residual gap G5-b**. The MCP tool's description states that the
caller must be a human operator principal.

### A3b-D4 — Tests that exercise the real authorization model

New tests:

- a service test with real `CoreProjectAuthorizationService` instances (agent
  principal id and agent-projects configured, membership repository mocked)
- an integration test resolving a real JWT-shaped principal through
  `RequestAuthenticatedPrincipalResolver`

Cases covered: owner allowed; configured agent allowed on its project and
refused on another; reader allowed to read and refused to trigger; unknown
agent refused.

### A3b-D5 — Diagnostic catalog for A4 codes (cosmetic)

Add `JAR_RELOAD`, `JAR_RELOAD_INITIALIZE_RESPONSE` and `SESSION_BUSY` to the
runtime's non-diagnostic codes, so the A4 events no longer render as
`MCP_UNKNOWN_DIAGNOSTIC`.

## Acceptance criteria

1. Through MCP, as the configured agent, `get_adr_indexing_readiness`,
   `plan_adr_indexing` and `get_adr_indexing_status` succeed for `devlog-ai`,
   and are refused (404) for a project outside `agent-projects`.
2. `start_adr_indexing` succeeds for the owner and for the configured agent on
   its project; it is refused for a reader, another agent or another
   project. The admin-trigger gate still yields 409 when disabled.
3. The quota resume is unchanged: 403 for the agent, allowed for a human
   operator.
4. The real-model tests (A3b-D4) pass, and the existing ADR admin, plan,
   readiness and status tests stay green.
5. Runtime events for jar reloads no longer show `MCP_UNKNOWN_DIAGNOSTIC`.
6. **Live proof after deployment:** `get_adr_indexing_readiness` called
   through MCP returns the readiness document. The backend and the MCP jar
   are deployed by the agent (the backend with `phase-b-compose.sh`, the MCP
   jar with `deploy.py`).
7. The full Backend, MCP, AI Engine and `tools/devlog_mcp` suites stay green.

## Decision points

- **A3b-P1:** the configured MCP agent model (D1/D2) rather than delegation
  grants. *Recommended:* it is agent-drivable today and matches the existing
  mutating MCP tools. Delegation stays available for human-scoped access, but
  issuing a grant is a manual step.
- **A3b-P2:** readers may read readiness, plan and status, but not trigger
  indexing. *Recommended.*
- **A3b-P3:** keep the quota manual resume human-operator only, as residual
  gap G5-b. *Recommended:* it is a rare safety override, and automatic probes
  handle normal recovery. The alternative is an opt-in agent authority behind
  a disabled-by-default flag.
- **A3b-P4:** include the cosmetic diagnostic fix (D5). *Recommended:* it is a
  trivial change.

## Implementation and validation record (2026-12-02)

**Phase A3b was accepted on 2026-12-02 by the human project owner.** AC6
(live proof through MCP) is executed after merge and agent-driven
redeployment.

Implemented as designed (A3b-D1–D5, A3b-P1–P4):

- `CoreProjectAuthorizationService.isConfiguredAgentFor(principal, projectId)`:
  true only for the configured, non-delegated `AI_AGENT` on a project listed in
  `agent-projects`.
- `AdrIndexingAdminService.Access { READ, TRIGGER }`, enforced by
  `requireAccess`:
  - READ = owner, or `isAuthorized(principal, project, "ADR_INDEXING_READ")`;
  - TRIGGER = owner, or the configured agent.
- Call sites:
  - `schedule` (backfill) → TRIGGER, with the admin gate;
  - the plan → READ, with the admin gate;
  - readiness → READ, without the admin gate;
  - status (`requireOwnedSource`) → READ.
- The quota resume is unchanged (human operator only). Residual gap **G5-b**
  is stated in the MCP tool description.
- Runtime: `JAR_RELOAD`, `JAR_RELOAD_INITIALIZE_RESPONSE` and `SESSION_BUSY`
  were added to the non-diagnostic codes.

Tests on the real authorization model (A3b-D4):

| Criterion | Test |
|---|---|
| AC1, AC2 | `AdrIndexingAccessModelTest` (5 tests, real `CoreProjectAuthorizationService`): owner, configured agent and reader can read; agent outside its projects, unknown agent and stranger are refused; trigger admits owner and agent only (reader, other project, unknown agent and delegated non-owner refused); the admin gate still applies to the agent; readiness stays readable with the gate off. |
| AC1, AC2 | `CoreProjectAuthorizationServiceTest.configuredAgentCheckExcludesReadersOtherAgentsAndOtherProjects`: also covers a delegated agent and an unconfigured agent id. |
| AC5 | `test_jar_reload.py::ReloadDiagnosticCodeTests`. |
| — | `AdrActivationReadinessServiceTest`: stub updated to the READ access level. |

Full suites:

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,220 tests,
  0 failures, 0 errors, 2 skipped**; JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **186 tests,
  0 failures**; coverage checks met.
- `tools/devlog_mcp/tests`: **112 passed, plus 18 subtests**.
- AI Engine: no change.

Not validated: **AC6, the live proof.** `get_adr_indexing_readiness` through
MCP must be checked after merge, once the agent has redeployed the backend
with `phase-b-compose.sh`. The MCP jar is redeployed with `deploy.py` (agent
hot reload), which carries only the updated `resume_embedding_quota`
description. The runtime diagnostic-code change takes effect at the next
supervisor start.
