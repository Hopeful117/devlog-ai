# Story 0310 — Web interface actions for a project reader

**Status:** Accepted by the human project owner on 2026-12-25. Merged in PR 478 (`63a5dd8d`).
**Type:** Interface correction. It aligns the web interface with the write rules of Stories
[0306](../0306-project-route-access/story.md), [0307](../0307-derived-content-route-access/story.md) and
[0309](../0309-project-content-write-access/story.md).
**Authorization:** scope handed over by the session that delivered Stories 0308 and 0309, on 2026-12-25. This Story is
not registered in DevLog yet.

## Problem

Since Stories 0306 to 0309, a project reader writes nothing: Core answers 404. The web interface still offered every
write action to a reader, who filled in a form and then got a "not found" error. The project API did not tell the
interface which role the caller has, so it could not do better.

## API contract: approved by the human project owner on 2026-12-25

`ProjectResponse` has a new field, `role`: `PROJECT_OWNER` or `PROJECT_READER`. The alternative, a boolean `canWrite`,
was not chosen.

| Caller | `/api/v1/projects` |
|---|---|
| Project owner or reader | its own role, in the list, detail, creation and update responses |
| User outside the project | unchanged: absent from the list, 404 on the detail |
| Configured agent, delegation | unchanged: 403, so no role is ever reported |
| Core itself | `role` is empty: there is no caller |

The value comes from the existing membership. No role, right, setting or migration is added, and no access check
changes. The MCP tool `register_project` returns the created project as Core sends it, so its result now contains the
field.

## Interface rules

- Write actions are hidden, not disabled. Data stays readable.
- They are shown only when the role is `PROJECT_OWNER`. A missing or unknown role shows none.
- Every project page tells a reader once, at the top, that only the owner can change the project.
- Analysis and proposal pages only know the project identifier. They look the role up in the project list. If that
  fails, the page says that the access could not be checked and offers no action.
- This is presentation only. Core remains the authority and checks every write again.

## Actions covered

| Screen | Hidden from a reader |
|---|---|
| Project page | edit, delete, freshness check, understanding, engineering event execution, new analysis, maintenance evaluation and finding actions, "Pending work" suggestions |
| Activity | new analysis |
| Knowledge | "Launch an analysis" link |
| Documentation | deliverable generation |
| Settings | add and archive notes; add, activate and deactivate sources |
| Analysis result and diagnostics | deliverable generation |
| Proposal review and proposal page | accept and reject (owner only, ADR-094) |

Creating a project and the personal AI settings do not depend on a project role and are unchanged.

## Acceptance criteria

- AC01: the project API returns the caller's own role to an owner and to a reader.
- AC02: it reports no role to an outsider, the configured agent or a delegation.
- AC03: a reader sees no write action on the covered screens, and still reads their content.
- AC04: a reader is told why the actions are missing.
- AC05: an owner keeps every action.
- AC06: a missing role or a failed lookup shows no write action.
- AC07: no Core access check changes.

Main evidence: `ProjectCallerRoleHttpIntegrationTest` (signed tokens, HTTP, PostgreSQL) for AC01 and AC02; the
component tests of each covered section, with and without write access, for AC03 to AC06.

The covered screens were also opened in a browser as an owner and as a reader, with signed tokens, against a
disposable Core and database. The AI Engine, Keycloak sign-in and the permanent installation were not part of that
check.

## Known limits

- The role is read when a page loads. If it changes meanwhile, the page keeps its actions until it is reloaded, and
  Core refuses them.

## Out of scope

- Any change to the access rules of Core or of the MCP server.
- Managing project members in the interface.
- Updating the permanent installation.
