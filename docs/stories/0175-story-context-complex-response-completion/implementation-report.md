# Implementation Report - Story 0175

## Result

Implemented the first bounded completion-policy slice in the working tree. No
commit or push has been performed. Human code review and Story acceptance remain
pending.

## Production Changes

- Added `story-context-completion-v1` accounting to Core Story Context budget
  decisions.
- Classified the current Story Context analysis contract as complex when it has
  at least ten required analysis fields.
- Rejected complex executions with an authorized output allowance below 4096
  tokens before provider invocation using
  `BUDGET_COMPLETION_ALLOWANCE_INSUFFICIENT`.
- Preserved Core model-capacity and serialized-prompt preflight checks.
- Added catalog resolution for the AI Engine's `chatgpt` provider identity so
  Core can apply the documented ChatGPT model-capacity policy.
- Added `requiredOutputLimit` to bounded task snapshot budget accounting.
- Applied the accounting fields to initial and follow-up Story Context
  submissions.
- Added a shared AI Engine output-allowance helper. Story Context providers now
  require Core-authorized `maxOutputTokens` instead of silently falling back to
  their local default.
- Updated supported provider adapters: ChatGPT, OpenAI, Anthropic, Gemini and
  OpenRouter.
- Updated `TOOLS.md` with the completion-policy and operator diagnostic
  behavior.

## Tests Added/Modified

- `StoryContextBudgetPreflightTest`: complex output allowance rejection and
  required allowance accounting, including the `chatgpt` catalog identity.
- `test_chatgpt_provider.py`: missing Core-authorized Story Context allowance
  is rejected before provider invocation.

## Commands Executed

```bash
./backend/mvnw -pl backend test -Dtest=StoryContextBudgetPreflightTest,StoryContextSubmissionServiceTest,AnalyzeStoryContextUseCaseTest -B
python3 -m py_compile app/providers/base.py app/providers/chatgpt.py app/providers/openai.py app/providers/anthropic.py app/providers/gemini.py app/providers/openrouter.py tests/test_chatgpt_provider.py
./backend/mvnw -pl backend -am clean verify -B
./backend/mvnw -pl mcp-server test -B
git diff --check
```

## Test Results

- Focused backend tests: PASS, 31 tests.
- Full backend verification: PASS, 1605 tests; JaCoCo checks passed.
- Full backend verification after the catalog alias fix: PASS, 1608 tests;
  JaCoCo checks passed.
- MCP module tests: PASS, 70 tests.
- Python syntax compilation: PASS.
- Python pytest tests: BLOCKED; `python3 -m pytest` reports that pytest is not
  installed in the environment.
- Runtime services were rebuilt successfully. The active AI Engine fallback is
  still `2500`, but Story Context now rejects that fallback unless Core sends an
  explicit allowance. The active MCP principal currently has empty Core
  `allowedParameters`, so the live request is correctly blocked before provider
  invocation until `maxOutputTokens=4096` is saved through the Core AI
  configuration API/UI.
- DevLog MCP post-rebuild validation was unavailable because the MCP execution
  returned transport `EOF`/HTTP 500 diagnostics during the service restart
  window. During the first rebuilt-runtime attempt, backend logs confirmed the
  request reached Core and was rejected with `BUDGET_CAPACITY_UNKNOWN` before
  the provider because of the `chatgpt` catalog-identity mismatch. That
  mismatch is now covered by a regression test and fixed; a subsequent live
  request was not completed because the MCP transport returned `EOF` during
  restart.

## Documentation

Documentation update: `TOOLS.md` documents the completion policy, rejection
code, threshold and provider fallback rule.

## Vault Outcome

- Vault consulted: NO; repository Story, ADRs, implementation and tests were
  sufficient.
- Vault action: no vault action.

## Known Limitations

- The 8192-token minimum is a bounded policy for the current complex output
  contract, not evidence that every provider/model will complete successfully.
- The default output ceiling permits REDUCED Story Context; STANDARD and COMPLEX
  requests fail closed until an explicitly configured compatible higher
  allowance is available.
- The active AI Engine container was observed with a `2500` output ceiling;
  Core authorization remains independently governed and was not silently raised.
- A live complete complex response was not validated in this environment.
- Python behavioral coverage remains unavailable until pytest is installed.

## Commit/Push

- Commit created: NO
- Push performed: NO

## Readiness

READY_FOR_CODE_REVIEW

## Follow-up Addendum — Operational Output Ceiling Governance (2026-12-05)

This later, separately authorized hotfix addresses the distinct case where Core
authorized the REDUCED policy target of 8,192 tokens while the AI Engine's
`LLM_MAX_OUTPUT_TOKENS` operational setting was 2,500. Previously, the Story
Context provider path trusted Core's value and did not apply that local
ceiling.

Core now computes the per-generation authorization as the minimum of the
completion-policy target/maximum, the shared operational ceiling, and any
operation-specific `maxOutputTokens`. `LLM_MAX_OUTPUT_TOKENS` is the single
operational setting passed to both Core and AI Engine by Docker Compose. Missing,
invalid, or policy-minimum-incompatible values fail closed before dispatch.
The AI Engine independently applies the minimum of Core authorization, its
local configured ceiling, and any existing per-turn investigation allowance;
it never increases Core's authorization. Corrective generations pass through
the same clamp.

Provider-free tests reproduced the prior 8,192-token provider payload and now
assert the mock receives the strictest limit, including corrective attempts.
The limit is per generation; this hotfix does not add a cumulative operation
budget. Existing investigation accounting is unchanged.

### Configuration compatibility and residual limits

- The live local AI Engine container was observed with
  `LLM_MAX_OUTPUT_TOKENS=2500`; the live backend container had no such variable.
  The checked-out `.env` and deployment `.env` did not contain the setting.
  Docker Compose now propagates the same variable to both services, with its
  default of 2,500. No deployment or restart was performed.
- At 2,500, Core can authorize REDUCED requests (minimum 2,048) while remaining
  below the operational ceiling. STANDARD (minimum 4,096) and COMPLEX (minimum
  8,192) requests are rejected at this default; deployments that need those
  classes must configure a compatible value through the existing
  `LLM_MAX_OUTPUT_TOKENS` setting. The explicit fail-closed check remains.
- The provider mock verifies the effective output parameter and the AI Engine
  trace event; Core preflight tests verify the canonical authorization and
  accounting source. No external provider call was made for these validations.
- Input-token estimates remain approximate. Delivery/generation efficacy has
  not been demonstrated in a live provider run, and no complete economic
  validation was performed.
