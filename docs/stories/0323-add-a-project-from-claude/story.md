# Story 0323 — Add a Project from Claude and the Shell

## Status

**IMPLEMENTED on 2026-12-29, merged, awaiting acceptance.** The project owner validated D1 to D4 and accepted
[ADR-096](../../decisions/ADR-096.md) the same day, with the implementation. Published as V117 and
[rehearsed on a disposable copy](../../investigations/repetition-v117-ops-43.md). [Installed](../../investigations/mise-a-jour-v117-ops-43.md) on 2026-12-29. Not registered in DevLog.

**DevLog preflight:** `DEVLOG_CONTEXT_ERROR`, no DevLog tool in this session. Everything below was read in the repository at
`bf71630e`.

## Objective

The user asks Claude to add a project, confirms once, and finds it in the web interface, readable by Claude and followed,
without editing a file or restarting anything.

## Problem

| Today | Evidence |
|---|---|
| `register_project` can never succeed from Claude: Core accepts only a signed-in human | `ProjectController.create`, `ProjectOwnershipEligibility` |
| It sends two requests. If the second fails, a project without a repository remains | `RegisterProjectTool.doRegisterProject` |
| The new project is closed to Claude until a setting is edited and Core restarts | `CoreProjectAuthorizationService`, constructor |
| Any repository address is stored unchecked, then given to Git | `CreateSourceRequest`, `LsRemoteRepositoryRevisionProbe` |
| The branch is assumed to be `main` | `RegisterProjectTool.doRegisterProject` |
| `list_projects` only reads, but is announced as modifying data, so Claude may ask for a needless permission | [Installation report](../../investigations/mise-a-jour-v116-ops-42.md) |

## Design

### What the user sees

1. "Add the repository `https://github.com/me/tool` to DevLog."
2. Core checks everything that can be refused and builds a plan.
3. DevLog opens one dialog with a box to tick:

   > **Add a project** — «Tool» (`tool`)
   > Repository: `https://github.com/me/tool`, branch `main`, currently at `1a2b3c4d`
   > Owner: the owner of `devlog-ai` and `trading-os`
   > Claude will be able to read this project.
   > The repository will be followed. Extracts of its ADRs may be sent to the embedding provider.

4. After confirmation, Core creates everything in one transaction. The follow-up imports the repository at its next pass,
   about five minutes later. If the follow-up is off, the answer says to run `sync_project_history`.

The last two lines reflect the real settings of the installation: nothing is announced if the follow-up or the indexing is off.

### Core

- `ProjectAdministrationService` gains `CREATE`, with a plan, a digest and a record like the other operations. The digest
  covers the name, slug, address, branch, owner and settings shown. The remote head is shown but not covered: a commit pushed
  while the dialog is open must not cancel the operation.
- One transaction writes the project, owner, ownership receipt, repository, agent access and operation record.
- A name, slug or repository already in use is refused before the dialog. So a repeated call after a lost response creates
  nothing twice.
- Migration `V117`: the `CREATE` operation, the new actor kind of the ownership receipt, and a table
  `project_agent_access` that follows the project by cascade.
- Agent access is the configured list **or** a row in that table, in the one place that decides it today.
- A repository address is also protected from being read as a Git option, for every existing path.

### MCP

`register_project` keeps its name, takes a name, a repository address and optionally a description and a branch, and uses the
dialog of ADR-095. The two old direct calls disappear. `list_projects` is announced as read-only.

### Shell

- `compose.sh projects add NAME REPOSITORY_URL [BRANCH]`: same plan, then the slug to type.
- `compose.sh projects agent SLUG open|close`: opens or withdraws Claude's access stored in Core. If the project is
  also in the configured list, closing it says that the list must be edited.

## Validated decisions

1. **D1 — Owner.** The single person who already owns projects on this installation. If there are several, refuse
   and use the web interface.
2. **D2 — Claude's access.** Open the new project to Claude at once, as the dialog states, with a shell command to
   withdraw it. Decisions confirmed from Claude stay closed for it.
3. **D3 — Follow-up.** The repository is followed from the start, ADR extracts included. If its ADRs must not
   leave the machine, decline: a repository followed but never indexed needs a new setting, as noted in Story 0321.
4. **D4 — Accepted repositories.** From Claude, public `https://` addresses on GitHub, GitLab and Bitbucket only.

## Acceptance Criteria

1. With the setting off, `register_project` is refused before a dialog opens and nothing is contacted.
2. A refusal, a closed dialog, an unticked box, a timeout or a client without dialogs creates nothing.
3. Any failure during the creation leaves no project, repository, membership, access or record.
4. A second identical call creates nothing and says why.
5. No owner, or several, makes Core refuse. No parameter can influence the owner.
6. The new project appears in its owner's web interface and is readable by Claude, without a restart.
7. Claude's access to existing projects does not change. Closing the access works at once.
8. An address with credentials, another scheme or host, a leading dash or a local path is refused before Git runs.
9. Names and descriptions cannot add lines to the dialog.
10. Deleting the project removes its access. Creating it again with the same slug opens it only by a new confirmation, unless
    the slug is in a configured list; the dialog then says so.
11. On a disposable installation, one project is added from Claude and one from the shell, then imported by the follow-up.

## Risks

- **Private repositories.** The standalone installation gives Core no Git credentials, so a private repository is refused with a
  clear message. Supporting them is a separate subject, because it means storing a secret.
- **First index.** A repository with many ADRs may send many extracts. The existing budgets and quota apply.
- **An uncertain owner.** If a second person becomes an owner, creation from Claude stops until this rule is revisited.

## Out of Scope

Private repositories, adding a second repository to a project, renaming, managing members, and giving an owner to the
projects that have none. The rule of D1 would also allow that last point without copying a token: it can be a next Story.

## Effort

**M**: one migration, one operation in the existing service, one rewritten tool, two shell commands and their tests. Publishing
and updating the installation come after, each with its own agreement.

## Implementation record — 2026-12-29

### Differences from the design

- Creation is its own Core service, `ProjectCreationService`. It shares the setting, the dialog, the digest rule and the record
  table with ADR-095, but not the plan type: a project to create has no identity or inventory yet.
- Withdrawing and restoring Claude's access are two recorded operations, `OPEN_TO_AGENT` and `CLOSE_TO_AGENT`, that only the
  shell can run.
- A description given by Claude is limited to 160 characters and written on one line.
- Two people creating at the same time are serialized by a table lock, held only for the insertions. The remote is read before,
  outside the transaction.
- The project list given to Claude now says which projects it can read.

### Trial on a disposable installation

The published V116 application was installed, then replaced by this branch's Core, server and shell script. V117 was applied to
it. The tool was called by a scripted client that answers the dialogs, not by Claude itself.

| Check | Result |
|---|---|
| No owner on the installation | Refused, with the web interface as the way out |
| Credentials in the address, a leading dash, another host | Refused before a dialog |
| Dialog declined, box not ticked | Nothing created |
| `devlog-ai` added through the tool, second identical call | Created once, second call refused |
| Another repository added from the shell | Created |
| Access closed from the shell | The project is no longer found by the tool, without a restart |
| First import by the follow-up | Noticed 4 min 50 s after the addition. 1,517 commits and 302 Stories imported for `devlog-ai`, 61 commits for the other, without a manual call |
| Added project deleted through the tool | Its access and its content are gone |
| Setting off | Refused before a dialog |

Known limits: the display in the real Claude applications and in the web interface was not exercised. Extracts of ADRs were
not sent, because indexing was off.
