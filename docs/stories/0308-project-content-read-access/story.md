# Story 0308 — Project access control on project content reads

**Status:** Accepted by the human project owner on 2026-12-25. Merged in PR 477 (`817ba67e`).
**Type:** Security correction. It closes the read half of the known limits of
[Story 0307](../0307-derived-content-route-access/story.md) and builds on it.
**Authorization:** scope handed over by the session that delivered Story 0307, on 2026-12-25. This Story is not
registered in DevLog yet.

## Problem

Twelve controllers returned the content of a project to any valid token. Reproduced over HTTP with signed tokens, two
projects and two owners, before the correction: a user with no link to the project read its artifacts, milestones,
sources, commits and diffs, Stories, human context, freshness, maintenance findings and assessments, and its full
Engineering Story context. Building that context, or a Story change briefing, also reached the project's Git
workspace on behalf of that user.

## Scope: reads only

The configured agent legitimately uses part of the writes of the same controllers through MCP, so the owner-only rule
of Stories 0306 and 0307 could not be applied as it is. They needed a human decision and are handled by
[Story 0309](../0309-project-content-write-access/story.md). The reads follow the existing rule.

## Rules

Same read rule as Stories 0305 to 0307, through `ProjectRouteAccess`. No role, scope, setting or migration is added.

| Caller | Read |
|---|---|
| No token | 401 |
| User outside the project | 404 |
| Project reader or owner | allowed |
| Configured agent | its projects, otherwise 404 |
| Delegation | its own project with `MCP_ENGINEERING_CONTEXT_READ`, otherwise 404 |
| Core itself | internal, unchanged |

A forbidden identifier and an unknown one get the same answer. Lists of an unknown project, and its latest freshness
check, therefore answer 404 instead of an empty list or 204. The Story context and the change briefing check access
before the build, so a refused call never reaches Git.

## Routes covered

- `GET /api/v1/artifacts/{id}`, `/project/{projectId}`, `/project/{projectId}/type/{type}`
- `GET /api/v1/documentations/{id}`, `/project/{projectId}`, `/project/{projectId}/type/{type}`
- `GET /api/v1/milestones/{id}`, `/project/{projectId}`, `/project/{projectId}/status/{status}`
- `GET /api/v1/sources/{id}`, `/project/{projectId}`
- `GET /api/v1/project-history/projects/{projectId}/commits`, `/commits/search`,
  `/repositories/{repositoryId}/commits/{commitHash}/context`
- `GET /api/v1/projects/{projectId}/stories`, `/{storyId}`, `/resolve`
- `GET /api/v1/projects/{projectSlug}/stories/{storyId}/change-briefing`
- `GET /api/v1/projects/{projectId}/context-inputs`
- `GET /api/v1/projects/{projectId}/freshness-checks/latest`, `/summary`
- `GET /api/v1/projects/{projectId}/maintenance-findings`
- `GET /api/v1/projects/{projectId}/maintenance-assessments`, `/findings/{findingId}`
- `GET` and `POST /api/projects/{projectId}/engineering-story-context` (the `POST` only carries a longer description)

## Legitimate callers

- **Web interface:** reads Stories, briefings, sources, freshness, context inputs and maintenance findings with the
  user's token.
- **MCP tools:** `list_project_stories`, `get_project_baseline_status` (freshness) and the lookup of the active source
  used by `refresh_project_baseline`, `sync_project_history` and the ADR indexing tools did not forward the delegation
  of the request, so a delegated call would now have been refused. They forward it.
- **`tools/standalone`:** calls none of these routes.
- **Core:** calls the services directly and is not affected.

## Defect corrected on the way

Reading an existing documentation answered 500 to everyone, its owner included: the content is a PostgreSQL large
object, which cannot be read outside a transaction. The reads are now transactional. The access check needs it, since
it loads the document to find its project.

## Acceptance criteria

- AC01: the defects are reproduced by tests that fail before the correction.
- AC02: without a token, every covered read is refused.
- AC03: a user outside the project reads nothing, and the refused call never reaches the Git workspace.
- AC04: a forbidden identifier and an unknown one get the same answer.
- AC05: agents and delegations stay within their projects and scopes.
- AC06: readers and owners still read.
- AC07: the MCP tools that read these routes forward the delegation of the request.

Main evidence: `ProjectContentReadAccessHttpIntegrationTest` (signed tokens, HTTP, security filters, PostgreSQL; the
Git workspace is a test double). Before the correction, 5 of its 6 tests failed, two of them (readers and delegations
on their own project) partly because of the documentation defect.

## Known limits

- MCP resources (`devlog://…/stories`, `/commits`, `/freshness`, `/change-briefing`) do not receive the request
  context (`AGENTS.md`, section 15) and ignore a delegation sent with the request. The caller is judged on its own
  access, as already described in Story 0307.

## Out of scope

- Access rules in the MCP server, the web interface and the database schema.
- Updating the permanent installation.
