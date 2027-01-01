# Repository Analysis — Story 0327

Status: **approved by the project owner on 2026-12-31, with D7**. Read at `7680d55a`; installation on `2a442ebe`, read only. DevLog: no usable
context (see the Story). No call to a model, no test run.

## Recording usage of a cut answer (D2)

- `providers/chatgpt.py`, `_stream`: `usage` is read only on `response.completed`.
- `services/interaction_trace.py` builds token counts from an `error.usage` dictionary, but that path also marks the
  trace `PARSING_FAILED` / `PARSING`. An incomplete response must stay `PROVIDER_FAILED`: the branch needs changing.
- Reasoning tokens are not a field of the trace. Proposed: input, output and total in the trace, reasoning in the logs.
  This narrows D2 and avoids a contract change.

## The allowance (D4)

- Core sends the value: `StoryContextOutputTokenCeiling.resolve`, read by `StoryContextBudgetPreflight` (submission and
  follow-up). A stored value belongs behind `resolve`.
- The AI Engine caps the investigation reserve with its own setting
  (`_effective_investigation_allowance`); it must use the authorized value.
- `docker-compose.yml` passes `LLM_MAX_OUTPUT_TOKENS`; the standalone compose file does not.

## Recognizing the operator (D5)

It can be done with what exists:

- `personal_installation_operator_enrollments` (V109) holds `installation_id`, `issuer`, `operator_subject`, `state`,
  with one active row per installation. Your installation has one.
- Core already receives `DEVLOG_STANDALONE_INSTALLATION_ID`, and a signed-in human is identified by the token subject.
- Rule: a human, not delegated, whose subject and issuer match the active enrollment. Without an enrollment (for
  example the development stack), nobody can change the value and the configured default applies.
- Not verified: that the subject you sign in with is the enrolled one.

## Changing it by an agent (D6): one decision is needed

A call from the MCP server reaches Core as an **AI agent principal**, not as the operator, so D5 as written refuses it.
Existing precedents (project administration, proposal decisions) let that principal act when the installation's
configuration allows it, after a dialog shown by the MCP server. Core cannot verify that the dialog happened.

**D7 — proposed:** accept the MCP agent principal for this setting only when
`KEYCLOAK_MCP_PROJECT_ADMINISTRATION_ENABLED` is already on (it is on yours), and only after the dialog; record the
change as confirmed by the client, not by the operator. This widens what that switch allows.

The alternatives are a new switch, which means changing the standalone environment lists checked by the succession
tooling, or no MCP change at all, leaving the settings page only.

## Surfaces and storage

- New migration after `V117`: the current value and an append-only history.
- MCP: a new tool using `ConfirmationDialog`.
- Frontend: `settings/ai` exists (`features/ai-configuration`), currently about connecting a provider.

## Tests affected

`StoryContextBudgetPreflightTest`, AI Engine configuration, wire contract and ChatGPT provider tests; new tests for
the operator rule, the endpoints, the tool and the page.

## Risks

- A new privileged write: security review required.
- A migration on the permanent installation.
- `usage` on an incomplete event from the ChatGPT backend remains unverified.

## Recommendation

Proceed, with D7.
