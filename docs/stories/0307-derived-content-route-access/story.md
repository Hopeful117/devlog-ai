# Story 0307 — Project access control on routes that repeat protected content

**Status:** Accepted by the human project owner on 2026-12-25. Merged in PR 476 (`6f941ef2`).
**Type:** Security correction. It closes the first group of known limits of
[Story 0306](../0306-project-route-access/story.md) and builds on it.
**Authorization:** scope handed over by the session that delivered Story 0306, on 2026-12-25. This Story is not
registered in DevLog yet.

## Problem

Eight controllers returned the content protected by Story 0306 by another path, to any valid token. Reproduced over
HTTP with signed tokens, two projects and two owners, before the correction:

- every read listed below returned the content of another project, including the full AI prompts and responses;
- a user with no link to the project could create and change its AI tasks, send an AI result for one of them, start a
  paid deliverable generation, create knowledge events and relations, and **delete** relations.

## Rules

The rules are those of Story 0306, applied through the same `ProjectRouteAccess`. No role, scope, setting or migration
is added.

| Caller | Read | Write |
|---|---|---|
| No token | 401 | 401 |
| User outside the project | 404 | 404 |
| Project reader | allowed | 404 |
| Project owner | allowed | allowed |
| Configured agent | its projects, otherwise 404 | 403 |
| Delegation | its own project with `MCP_ENGINEERING_CONTEXT_READ`, otherwise 404 | 403 |
| Core itself | internal | internal |

Three routes needed more than a check on one identifier:

- **Relations by entity.** A relation can name an entity of another project. The list is filtered by the project of
  each relation, so a caller who can read none gets an empty list, as for an unknown entity.
- **Evidence.** The owning project is looked up from the reference, before the resolution, because resolving a
  document synchronizes its Git source. An unknown Git source now answers 404 instead of 503, like a forbidden one.
- **AI result.** See below.

### Writes: decided by the human project owner on 2026-12-25

No document said who may write through these routes. They are reserved for the human project owner, as in Story 0306.
The visible effect is that a **project reader can no longer generate a deliverable from the web interface**. Agents and
delegations cannot write through these routes either.

## Routes covered

| Read | Write |
|---|---|
| `GET /api/v1/ai-tasks/{id}`, `/correlation/{correlationId}`, `/analysis/{analysisId}` | `POST /api/v1/ai-tasks`, `/{id}/submit`, `/start`, `/complete`, `/fail` |
| `GET /api/v1/ai-interaction-traces/task/{aiTaskId}`, `/analysis/{analysisId}` | none |
| `GET /api/v1/analyses/{analysisId}/profile`, `/api/v1/projects/{projectId}/latest-profile` | none |
| `GET /api/v1/deliverables/{id}`, `/project/{projectId}`, `/analysis/{analysisId}` | `POST /api/v1/deliverables` |
| `GET /api/v1/evidence/resolve`, for its ten reference families | none |
| `GET /api/v1/knowledge-events/{id}`, `/project/{projectId}` | `POST` |
| `GET /api/v1/knowledge-relations/{id}`, `/project/{projectId}`, `/source/…`, `/target/…` | `POST`, `DELETE` |
| `GET /api/v1/projects/{projectId}/timeline` | none |
| none | `POST /api/v1/ai/tasks/{correlationId}/result` |

## Legitimate callers

- **AI Engine:** it does **not** call `/api/v1/ai/tasks/{correlationId}/result`. `CoreCallbackClient` sends every result
  to `/api/v1/story-context-agent/tasks/{id}/callback`, which is signed and unchanged. No other caller of the first
  route was found in the repository, so it follows the owner rule instead of staying open to any signed-in user.
- **Web interface:** reads AI tasks, profiles, deliverables and the timeline, and generates deliverables, with the
  user's token.
- **MCP server:** uses `ai-tasks/{id}` (`analyze_story_context`) and `evidence/resolve` (`devlog://evidence/…`). Both
  calls leave the headers to `BearerTokenAuthInterceptor`, which adds the identity of the request but only the
  delegation configured on the server, not the one of the request (see the known limits). No change was made.
- **Core:** calls the services directly and is not affected.

## Acceptance criteria

- AC01: the defects are reproduced by tests that fail before the correction.
- AC02: without a token, every covered operation is refused.
- AC03: a user outside the project reads nothing, whatever the identifier or evidence family.
- AC04: a refused call changes no data, starts no generation and synchronizes no Git source.
- AC05: agents and delegations stay within their projects and scopes.
- AC06: a forbidden identifier and an unknown one get the same answer.
- AC07: readers and owners still read, and owners still write.

Main evidence: `DerivedContentRouteAccessHttpIntegrationTest` (signed tokens, HTTP, security filters, PostgreSQL).
Before the correction, 8 of its 11 tests failed. The AI Engine and the Git workspace are replaced by test doubles, so
the successful resolution of a document by an authorized user is not covered over HTTP.

## Known limits

- `devlog://evidence/…` ignores a delegation sent with the request: MCP resources do not receive the request context
  (`AGENTS.md`, section 15). The caller is judged on its own access. A caller that relies only on such a delegation now
  gets 404 where it used to get the content, as already happens with the resources that resolve a project first.
- `analyze_story_context` (deprecated) reads `ai-tasks/{id}` to detect a failure early. If the delegation configured on
  the server lacks `MCP_ENGINEERING_CONTEXT_READ`, a failed analysis is now reported as a timeout. Successful analyses
  are not affected.
- Creating a relation does not check that its two entities belong to the project. Core reads relations by project, so
  this exposes nothing, but the relation can be meaningless.
- The second group of Story 0306 is still open to any valid token: `artifacts`, `documentations`, `milestones`,
  `sources`, `project-history`, `stories` and their change briefing, `context-inputs`, `freshness-checks`,
  `maintenance-findings`, `maintenance-assessments`, `engineering-event-executions`, `engineering-story-context` and
  `understanding-executions`. It was read in the code, not tested. It is a separate Story because the configured agent
  legitimately writes there through MCP (register, start, complete and synchronize Stories, import history, add a
  source, refresh the baseline), so the owner-only rule would break these tools. A human must first decide what the
  agent may write. These MCP calls, `requireActiveSourceId` and the freshness summary also pass no request delegation.

## Out of scope

- ADR-094 decisions, access rules in the MCP server, the web interface and the database schema.
- Removing the unused AI result route.
- Updating the permanent installation.
