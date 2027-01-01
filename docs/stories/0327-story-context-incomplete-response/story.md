# Story 0327 — Stop Cutting Story Context Answers, with an Allowance the Owner Can Set

## Status

**IMPLEMENTED on 2027-01-01**, waiting for review of the pull request. The project owner validated D1 to D6 and D7,
approved the analysis, the plan and option A, and authorized the commit and pull request. Not deployed, so criteria 3
and 4 are open. Not registered in DevLog. See the [implementation report](implementation-report.md).

**DevLog preflight:** none new. The last run on this subject area (`792edd28`) ended `FAILED` for the very cause this
Story addresses. Read at `7680d55a`, and in the database and logs (read only) of an installation running `2a442ebe`.

## Objective

A Story Context answer fits its output allowance, and when one does not, the trace says how many tokens were used.

## Problem

Story Context tasks since 2026-12-24, model `gpt-5.6-luna`, allowance 2500 output tokens:

| Observation | Value |
|---|---|
| Tasks cut with `response.incomplete`, `max_output_tokens` | 14 |
| Completed tasks | 14 |
| Output tokens of completed answers | 1163 to 2178, median 1581 |
| Reasoning share, in 8 logged calls | 232 to 516 tokens |
| Mean duration, cut against completed | 48 s against 33 s |
| Token usage recorded for a cut answer | none |

`max_output_tokens` counts reasoning and visible output together (OpenAI Responses API documentation). The margin above
the median completed answer is about 900 tokens. The request sets no reasoning effort.

`OpenAiChatGptProvider._stream` reads `usage` on `response.completed` only, so nothing tells how far a cut answer was
from finishing.

## Constraints (ADR-079)

- A production allowance change is a reviewable policy change, supported by measured completion, latency, cost and
  quality. It is not an automatic remedy.
- An incomplete response is terminal: not parsed, not retried, and its content is not kept in normal traces.

The earlier plan proposed keeping raw failed responses. ADR-079 rules that out for incomplete ones; it is dropped.

## Decisions to validate

1. **D1 — Measure, then raise.** Compare allowances of 2500 and 6000 on five questions that were cut, one call each
   (ten calls on the owner's ChatGPT plan). Adopt 6000 if all five complete with acceptable latency and grounding;
   otherwise report the figures and decide again.
   - Rejected: raise the default without measuring (contrary to ADR-079).
   - Rejected: shorten the answers or lower reasoning effort first. Both change quality and need their own evaluation.
2. **D2 — Record usage of cut answers.** When the incomplete event carries `usage`, record input, output and reasoning
   tokens in the interaction trace. Counts only, no content.
3. **D3 — No automatic retry.** ADR-079 is unchanged.

## Extension: an installation-wide setting

The permanent installation cannot change the allowance: its compose file does not pass `LLM_MAX_OUTPUT_TOKENS`. DevLog
already serves a `settings/ai` page. Its only roles are per project (`PROJECT_READER`, `PROJECT_OWNER`): nothing says
who may change a setting of the whole installation.

4. **D4 — One setting first.** The Story Context output allowance, from 256 to 32768, common to all projects. Core uses
   the stored value, else the configured default, from the next task and without restart. Model and provider stay as
   they are.
5. **D5 — Who may change it.** The installation operator only, never a project owner as such. How the running Core
   recognizes the operator is to be established in the repository analysis; if it cannot, this returns for decision.
6. **D6 — Two surfaces.** The DevLog settings page, and an MCP tool that applies a change only after the owner confirms
   it in a dialog, as `decide_proposals` does. An agent never raises its own limit alone.

Each change records the old value, the new value, the actor and the date. This is the reviewable policy change that
ADR-079 asks for.

The temporary override of the installation is no longer needed: D1 is measured once this is released.

## Design

- Core: a stored setting with its history (new Flyway migration), read by `StoryContextOutputTokenCeiling`; REST
  endpoints restricted by D5; MCP tool; settings page.
- AI Engine: the investigation reserve uses the allowance Core authorized, not its own `LLM_MAX_OUTPUT_TOKENS`.
- AI Engine, `providers/chatgpt.py`: read `usage` from `response.incomplete` and carry it on the error to the trace.
- Default: if D1 succeeds, change the configured defaults and `.env.example`.

## Acceptance Criteria

1. A cut answer whose event carries usage records the three counts; one without usage records `UNKNOWN`, never zero.
2. No content of an incomplete response is stored.
3. The measurement report gives, per call: allowance, completion, output and reasoning tokens, duration, and grounding
   outcome.
4. The default changes only if the D1 condition is met.
5. The operator changes the allowance from the settings page and by MCP; the next task uses it.
6. Anyone else is refused; a value outside the range is refused; nothing changes without the confirmation.
7. Without a stored value, the behaviour is the same as today.
8. Every change can be read back with old value, new value, actor and date.

## Risks and unknowns

- Not verified: that the ChatGPT backend sends `usage` on an incomplete response.
- A stored setting is a new privileged surface and needs a security review.
- The release carries a database migration to the permanent installation.
- A higher allowance uses more of the plan quota.
- In investigation mode the output reserve is twice the allowance, so a higher value leaves fewer investigation steps.
- Ten calls show whether 6000 is enough for these questions, not a failure rate.

## Out of Scope

Abstention rules (Story 0326), passage budget (lot 4), other providers' usage on failure.
