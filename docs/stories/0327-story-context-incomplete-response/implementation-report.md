# Implementation Report — Story 0327

Branch `story/0327-story-context-incomplete-response` from `7680d55a`. Committed and opened as a pull request on the owner's authorization. DevLog: no usable
context (see the Story).

## Done

- Cut answers record input, output and total tokens when the provider sends them, and stay `PROVIDER_FAILED`.
  Reasoning tokens are logged only (D2 narrowed in the analysis).
- Option A: the AI Engine caps Story Context with `LLM_MAX_OUTPUT_TOKENS` only when set.
- `V118`: append-only allowance history. The latest value takes precedence over the configured one.
- Operator and client-confirmed (D7) endpoints; MCP tools `get_` and `set_story_context_output_allowance`; section on
  `settings/ai`.

## Validation

| Suite | Result |
|---|---|
| Backend `clean verify` | 2777 tests, 0 failures, 5 skipped |
| MCP | 270 tests, 0 failures |
| MCP supervisor | 177 tests, pass |
| AI Engine `pytest` | pass |
| Frontend | lint, format, 389 tests, build pass (one existing style budget warning) |

No end-to-end run: nothing was deployed and no model was called. No SonarQube analysis.

## Security review

Independent, read-only: pass, no authorization bypass or leak. Two low findings, fixed: the history now records the MCP
client id and is no longer limited to 50 rows. Each change is also logged. The reviewer ran no tests and did not see
those fixes.

## Limits

- Criteria 3 and 4 (measurement, new default) wait for a release on the installation.
- Below 2048 tokens every Story Context request is refused (range approved in D4; the dialog and page say so).
- A lower limit in a user's AI configuration still applies (none is set on the installation).
- A follow-up question keeps its parent's allowance.
- `docker-compose.yml` passes no installation identity to Core, so that stack has no operator.
- Not verified: that the owner signs in with the enrolled subject; that the ChatGPT backend sends usage on a cut answer.

## Documentation

`README.md`, `AGENTS.md` §15, `docs/architecture.md`, `tools/standalone/README.md`, `.env.example`.
