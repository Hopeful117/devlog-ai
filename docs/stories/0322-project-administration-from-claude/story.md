# Story 0322 — Project Administration from Claude and the Shell

## Status

**INSTALLED, AWAITING ACCEPTANCE on 2026-12-29.** The human project owner validated D1 to D4 as proposed and
authorized the implementation, the merge and the publication the same day. [ADR-095](../../decisions/ADR-095.md) is
accepted. The update was [rehearsed on a disposable copy](../../investigations/repetition-v116-ops-42.md) with the published
versions, then [installed and enabled](../../investigations/mise-a-jour-v116-ops-42.md) with the owner's agreement. The owner
deleted `test-ee-validation` from Claude through the DevLog dialog. Not registered in DevLog. Acceptance is not given.

**DevLog preflight:** `DEVLOG_CONTEXT_ERROR`, no DevLog tool in this session. Everything below comes from the repository
at `9d7ea02f` and from a read-only inventory of the kept installation.

## Objective

The owner lists, stops following, archives and deletes projects by asking Claude, with one clear confirmation. The shell
offers the same operations when Claude is not available.

## Problem

`test-ee-validation`, an obsolete test project whose repository is gone, blocks step 4 of
[Story 0321](../0321-automatic-follow-up-on-installation/story.md). It has no owner, so DevLog offers no simple way to
remove it. The causes are listed in ADR-095.

## Scope

### From Claude

| Tool | Effect | Confirmation |
|---|---|---|
| `list_projects` | Every project: status, repositories, followed or not, with or without owner, counts of accepted knowledge | None, read-only |
| `set_project_source_active` | Follow or stop following one repository | Dialog, box to tick |
| `archive_project` | Archive or reactivate; an archived project is no longer followed | Dialog, box to tick |
| `delete_project` | Permanent deletion of a project **without accepted knowledge** | Dialog with inventory, slug to type |

### From the shell

`compose.sh projects list | source | archive | reactivate | delete`, with the same effects. `delete` prints the inventory and requires
the slug. It also accepts a project with accepted knowledge, after a second explicit confirmation.

### In Core

One service for the three entrances, the digest of the inventory, the append-only record of operations (one migration),
the follow-up that ignores archived projects, and the new setting `KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED=false`.

## Next Story: adding a project

Proposed as 0323, not written yet. `register_project` would work from Claude with the same confirmation. It has two
questions of its own: who owns the new project, and how the agent gets access to it without a restart. Separating it lets
the deletion, which blocks the follow-up, arrive first.

## Decisions, validated on 2026-12-29

1. **D1 — Trust.** *Proposed:* accept ADR-095: Claude may administer projects after a DevLog dialog, once the setting is on.
2. **D2 — Deletion from Claude.** *Proposed:* only projects without accepted knowledge. Others are archived from Claude,
   or deleted from the shell.
3. **D3 — Order.** *Proposed:* two Stories, removal first, then adding.
4. **D4 — Follow-up meanwhile.** *Proposed:* it stays off until `test-ee-validation` is deleted, as chosen for A3.

## Acceptance Criteria

1. With the setting off, every modifying call from the agent is refused before a dialog opens, and nothing changes.
2. A refusal, a closed dialog, a wrong slug, a timeout or a client without dialogs changes nothing.
3. A project without an owner can be handled; a project with accepted knowledge cannot be deleted from Claude.
4. An inventory that changed after it was shown makes Core refuse the deletion.
5. A deletion is complete or absent, on PostgreSQL with rows in every table linked to a project. It never deletes the Git
   repository itself.
6. Each operation leaves one record that survives the deletion. A lost response never causes a second operation.
7. An archived project produces no observation, import or index; reactivating it resumes them.
8. Project names and descriptions cannot add lines to the dialog.
9. On a disposable installation, a project like `test-ee-validation` is deleted from Claude, and another from the shell.

## Implementation record, 2026-12-29

- **Core:** `projectadministration/` holds the one service, the client endpoints under `/api/v1/project-administration` and
  the shell command. `V116` adds the append-only `project_administration_operations`. The web routes for archiving,
  deleting and following now use the same service and leave a record too.
- **MCP:** `ProjectAdministrationTool`, with the dialog helpers shared with `decide_proposals`. The launcher starts these
  calls with a token that outlives the dialog, as it already does for `decide_proposals`.
- **Shell:** `compose.sh projects`. It refuses to run on an installed version whose Core does not know the command.
- **Criterion 5:** a fixture puts a row in each of the 53 tables linked to a project. The test fails if a later migration
  adds a linked table and forgets it. Append-only ownership receipts are kept after a deletion.
- **Criterion 9:** done on a disposable installation with Core and the MCP server built from this branch, Keycloak and the
  published images of the other services. The dialogs were answered by a scripted client, not by Claude Code itself.

Choices made while implementing:

- `projects reactivate` is a shell command of its own, next to `archive`.
- The digest ignores the MCP telemetry tables: the call that asks for the deletion may itself add rows there.
- A call that would change nothing opens no dialog and leaves no record.
- With the setting off, `list_projects` still shows the projects already open to the agent.
- The local copy of a deleted repository is reported, not removed.

## Risks

- **Dialogs depend on the client.** Observed on 2026-12-25: Claude Code's own connection shows them, but the one provided by
  the desktop app does not. Without a dialog, the tool refuses and gives the shell command.
- **Deletion is permanent.** Restoring a backup would bring back the whole database, not one project.
- **Local copies.** The managed copy of a repository may remain on disk after a deletion. The implementation reports it.

## Out of Scope

Adding a project, renaming, managing members, giving owners to the existing projects, several users, and changes to the
web interface.

## Agreements needed after this design

Implementation, merge, publication, update of the installation, and enabling the setting each keep their own agreement.
`test-ee-validation` is deleted last, by the owner's own confirmation.
