# Story 0304 — Client-confirmed proposal decisions

**Status:** Accepted by the human project owner and merged on 2026-12-25 (PR 471).
**Type:** Feature with a security boundary (rest of step 2, and step 3, of [ADR-094](../../decisions/ADR-094.md)).
**Authorization:** direct human authorization of this scope on 2026-12-24. This Story is not registered in DevLog yet.

## Problem

After [Story 0303](../0303-proposal-decision-authority/story.md), only the web interface can decide on a proposal, one
at a time. The owner wants to decide from Claude, without letting a model approve AI output by itself.

## Scope

1. The MCP tool `decide_proposals` replaces `validate_proposal`. DevLog builds the confirmation dialog from data read
   from Core. A comment or a severity supplied by the assistant is shown as such.
2. A batch holds 1 to 20 proposals of one project and is recorded entirely or not at all. A refusal names the proposal.
3. Core returns a digest of each proposal's content for the dialog and refuses the batch if that content has changed.
4. A refusal, a closed dialog, an unticked box, a timeout, a disconnection or a client without the dialog records nothing.
5. The dialog waits up to 4 minutes, so that a default 5-minute token outlives it. This limit applies to every request
   the MCP server sends to its client.
6. `KEYCLOAK_MCP_CLIENT_DECISION_PROJECTS` lists the projects where the agent may submit confirmed decisions. It is
   empty by default. The project must also be listed in `KEYCLOAK_MCP_AGENT_PROJECTS`.
7. These decisions carry the `CLIENT_CONFIRMED` channel and the agent's identity. Migration V113 allows this channel and
   rewrites no decision.
8. The MCP launcher (`tools/devlog_mcp/runtime.py`) forwards the client's answer to a dialog without tracking it as a new
   request or renewing the token, and starts a `decide_proposals` call with a token that outlives the dialog. Before this
   change, an answer stayed recorded as a pending request and the next token renewal ended the session.

## Acceptance criteria

- AC1: Core refuses the batch from anyone but the configured agent, and on any project that is not enabled.
- AC2: everything Core can refuse beforehand is refused before the dialog opens.
- AC3: only an accepted dialog with a ticked box leads to a submission.
- AC4: when one proposal fails, including during promotion, no decision and no knowledge of the batch remains.
- AC5: what is recorded is what was shown; content changed since then is refused.
- AC6: text from a proposal or from the assistant cannot add lines to the dialog.
- AC7: sending the same batch again after a lost response decides nothing twice.

## Trust limits

They are those of ADR-094: DevLog cannot detect a client extension that answers in the user's place, and Core relies on
the MCP server's statement that the confirmation took place. No person is recorded as a verified reviewer.

## Still to be observed in the desktop app

A refusal, a dismissal, a confirmation after more than 20 seconds, and a dialog opened by the Companion module. ADR-094
requires them before the module's decision controls are accepted.

Observed on 2026-12-25 with the installed version: two confirmed batches were recorded, and a project that is not enabled
was refused before any dialog. The connection that the desktop app itself provides declares no elicitation support, so it
cannot be used to decide; Claude Code's own connection can. Details:
[rollout record](../../investigations/mise-a-jour-installation-decisions-claude-plan.md).

## Out of scope

- Decision controls in the Claude Companion module.
- Updating the permanent installation and enabling the setting.
- Project access checks on reading and creating proposals.
