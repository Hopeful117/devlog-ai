# Story 0309 — Project access control on project content writes

**Status:** Accepted by the human project owner on 2026-12-25. Merged in PR 477 (`817ba67e`).
**Type:** Security correction. It closes the write half of the known limits of
[Story 0307](../0307-derived-content-route-access/story.md); [Story 0308](../0308-project-content-read-access/story.md)
closed the read half.
**Authorization:** same handed-over scope as Story 0308; write rule approved by the human project owner on 2026-12-25.
This Story is not registered in DevLog yet.

## Problem

The writes of the remaining Core controllers only required a valid token. Reproduced over HTTP with signed tokens, two
projects and two owners, before the correction: a user with no link to the project could add and disable its sources,
register, start and complete its Stories, write notes and archive them, close maintenance findings, synchronize its
Git source and start AI executions on it.

## Rules

| Caller | Story workflow | Every other write |
|---|---|---|
| No token | 401 | 401 |
| User outside the project | 404 | 404 |
| Project reader | 404 | 404 |
| Project owner | allowed | allowed |
| Configured agent | projects in `KEYCLOAK_MCP_AGENT_PROJECTS`, otherwise 404 | 403 |
| Delegation | 403 | 403 |
| Core itself | internal | internal |

The owner rule is `ProjectRouteAccess.requireOwner` (Story 0306). The Story workflow uses the new
`requireOwnerOrAgent`, built on the existing `isConfiguredAgentFor` rule (Story 0270, A3b-D2). No role, scope, setting
or migration is added. Access is checked before any Git synchronization or AI execution.

### Decided by the human project owner on 2026-12-25

- The agent keeps the writes its MCP tools need; the human gate there stays the tool-call approval in the MCP client.
- The agent may not add a source. No tool needs it: `register_project` creates the project first, which only a
  signed-in human may do, so the agent never reaches the source step.
- A project reader writes nothing. In the web interface, a reader can no longer check freshness, refresh the project
  understanding, start an engineering event execution, change sources, write or archive notes, or act on
  maintenance findings.
- A delegation writes nothing.

## Routes covered

| Story workflow (owner or agent) | Owner only |
|---|---|
| `POST /api/v1/projects/{id}/stories`, `/{storyId}/start`, `/{storyId}/complete`, `/synchronize` | `POST /api/v1/artifacts`, `/documentations`, `/milestones`, `/sources` |
| `POST /api/v1/project-history/repositories/{repositoryId}/imports` | `PATCH /api/v1/sources/{id}/activation` |
| `POST /api/v1/projects/{id}/understanding-executions` | `POST /api/v1/projects/{id}/context-inputs`, `PATCH …/{inputId}/archive` |
| | `POST /api/v1/projects/{id}/freshness-checks`, `/engineering-event-executions`, `/maintenance-assessments` |
| | `POST /api/v1/projects/{id}/maintenance-findings/evaluations` and the ten `/{findingId}/…` actions |

## Acceptance criteria

- AC01: the defects are reproduced by tests that fail before the correction.
- AC02: without a token, every covered write is refused.
- AC03: outsiders and readers change no data, start no execution and never reach the Git workspace.
- AC04: a forbidden identifier and an unknown one get the same answer, including for the agent.
- AC05: the agent keeps the Story workflow on its projects, and only that.
- AC06: a delegation is refused, whatever its project.
- AC07: owners still write.

Main evidence: `ProjectContentWriteAccessHttpIntegrationTest` (signed tokens, HTTP, security filters, PostgreSQL).
Before the correction, the four refusal tests failed (outsiders and readers, agent, delegations, identical answers).
Git, the AI executions and the maintenance actions behind `/actions/…` are test doubles.

## Known limits

- An MCP server configured with `DEVLOG_MCP_DELEGATION_TOKEN` sends that delegation on every call, so its write tools
  (Stories, history import, baseline refresh) are now refused with 403.
- The MCP write tools do not forward a delegation sent with the request: Core then judges the agent on its own
  projects, never on the delegated one.
- `actedBy`, in the maintenance actions, is still taken from the request body and not from the token. Only the owner
  can now send it.

## Out of scope

- Access rules in the MCP server, hiding refused actions in the web interface, and the database schema.
- Updating the permanent installation.
