# Story 0306 — Project access control on analysis and knowledge routes

**Status:** Accepted by the human project owner on 2026-12-25. Merged in PR 475 (`129a1434`).
**Type:** Security correction. It closes the gap that [Story 0305](../0305-proposal-project-access/story.md) listed under
known limits, and builds on it.
**Authorization:** scope handed over by the session that delivered Story 0305, on 2026-12-25. This Story is not
registered in DevLog yet.

## Problem

The analysis (except `/result`), insight, decision, engineering event and challenge routes only required a valid token.
Neither the controllers nor the services they call checked the project. Reproduced over HTTP with signed tokens, two
projects and two owners, before the correction:

- all 21 read routes returned the content of another project;
- a user with no link to the project could create an analysis, start its AI execution, send its result to the desktop,
  create, change and **delete** decisions, and create and change challenges.

## Rules

| Caller | Read | Write |
|---|---|---|
| No token | 401 | 401 |
| User outside the project | 404 | 404 |
| Project reader | allowed | 404 |
| Project owner | allowed | allowed |
| Configured agent | projects in `KEYCLOAK_MCP_AGENT_PROJECTS`, otherwise 404 | 403 |
| Delegation | its own project with `MCP_ENGINEERING_CONTEXT_READ`, otherwise 404 | 403 |
| Core itself (AI callback, project understanding, deduplication) | internal | internal |

- Reading uses the rule of Story 0305 (`CoreProjectAuthorizationService.canReadProposals`). Writing uses the existing
  owner rule (`isProjectOwner`). No role, scope, setting or migration is added.
- A forbidden resource is answered like an unknown one. Lists for an unknown project or analysis therefore answer 404
  instead of an empty list.
- The check sits at the REST entry (`ProjectRouteAccess`), because Core calls the same services without a caller.

### Writes: decided by the human project owner on 2026-12-25

No document said who may write through these routes. They are reserved for the human project owner. The visible effect
is that a **project reader can no longer create or start an analysis from the web interface**, which any signed-in
user could do before. Agents and delegations cannot write through these routes either.

## Routes covered

| Read | Write |
|---|---|
| `GET /api/v1/analyses/{id}`, `/{id}/selected-evidence`, `/{id}/diagnostics`, `/{id}/warnings`, `/{id}/context`, `/project/{projectId}` and its `/type` and `/status` filters | `POST /api/v1/analyses`, `/{id}/workflow`, `/{id}/communicate` |
| `GET /api/v1/insights/{id}`, `/analysis/{analysisId}`, `/project/{projectId}` and its `/type`, `/severity`, `/duplicate-audit` variants | none |
| `GET /api/v1/decisions/{id}`, `/project/{projectId}` | `POST`, `PUT`, `DELETE` |
| `GET /api/v1/engineering-events/{id}`, `/api/v1/projects/{projectId}/engineering-events` | none |
| `GET /api/v1/challenges/{id}`, `/project/{projectId}` | `POST`, `PUT` |

## Legitimate callers

- **Web interface:** reads analyses, insights, decisions and events, and creates and starts analyses, with the user's
  token. It calls no decision or challenge write and not `/communicate`.
- **MCP server:** the decision, insight and engineering event resources first resolve the project, with the same
  identity, through a route that already applies the same read rule. `get_project_baseline_status` read the analysis
  without the delegation of the request, so a delegated call would have been refused; it now forwards it.
  `refresh_project_baseline` uses another route.
- **Core:** calls the services directly and is not affected.

## Acceptance criteria

- AC01: the defects are reproduced by tests that fail before the correction.
- AC02: without a token, every covered operation is refused.
- AC03: a user outside the project reads nothing, by resource, analysis or project identifier.
- AC04: a refused write changes no data, starts no AI execution and sends no message.
- AC05: agents and delegations stay within their projects and scopes.
- AC06: a forbidden identifier and an unknown one get the same answer.
- AC07: readers and owners still read, and owners still write.

Main evidence: `ProjectRouteAccessHttpIntegrationTest` (signed tokens, HTTP, security filters, PostgreSQL). Before the
correction, 6 of its 9 tests failed. The AI execution and the desktop message are replaced by test doubles.

## Known limits

Other controllers do not mention the caller either. No use of the project access rules was found in
their packages, but they were neither tested nor corrected here:

- same content by another path: `ai-tasks`, `ai-interaction-traces`, `analyses/{id}/profile`, `deliverables`,
  `evidence/resolve`, `knowledge-events`, `knowledge-relations`, `projects/{id}/timeline`;
- project content and actions: `artifacts`, `documentations`, `milestones`, `sources`, `project-history`, `stories`
  and their change briefing, `context-inputs`, `freshness-checks`, `maintenance-findings`, `maintenance-assessments`,
  `engineering-event-executions`, `engineering-story-context`;
- `understanding-executions` resolves the caller, but only to choose the AI credential.

Until they are handled, part of the content protected here may still be readable through them.

## Out of scope

- ADR-094 decisions, access rules in the MCP server, the web interface and the database schema.
- Updating the permanent installation.
