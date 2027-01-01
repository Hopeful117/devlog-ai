# Implementation Plan — Story 0327

Status: **approved by the project owner on 2027-01-01**. Base: `origin/main` `7680d55a`, branch
`story/0327-story-context-incomplete-response`. One pull request.

## Steps

### 1. Usage of cut answers (D2), AI Engine

- `providers/chatgpt.py`: on `response.incomplete`, read `usage` when present, attach it to `ChatGptProviderError`, and
  log reasoning tokens.
- `services/interaction_trace.py`: record the counts while keeping `PROVIDER_FAILED`, `PROVIDER_INCOMPLETE` and the
  provider phase. No content is stored.

### 1b. Engine ceiling (option A, approved on 2027-01-01)

The AI Engine caps Story Context with `LLM_MAX_OUTPUT_TOKENS` only when it is set; otherwise Core's authorized value
governs, up to 32768. Other uses keep 2500. `docker-compose.yml` and `.env.example` stop imposing 2500 on the engine.

### 2. Stored setting (D4), Core

- `V118`: table of allowance changes, append-only (old value, new value, actor, kind, confirmation source, date). The
  current value is the latest row. No row means the configured default.
- A new package `installationsetting`: entity, repository, service. Range 256 to 32768.
- `StoryContextOutputTokenCeiling.resolve` reads the stored value first.
- AI Engine: `_effective_investigation_allowance` follows the same ceiling as the provider.

### 3. Access (D5, D7), Core

- Read the current value: any authenticated caller. Read the history: operator only.
- Change by the operator: a human, not delegated, whose subject and issuer match the active enrollment of this
  installation.
- Change after client confirmation: a separate endpoint for the configured MCP agent principal, only when
  `devlog.security.mcp.project-administration-enabled` is on. Recorded as `CLIENT_CONFIRMED`.
- Both changes carry the value the caller saw; a different current value is refused.
- Anyone else, including every project owner and delegated identity: refused.

### 4. Surfaces (D6)

- MCP: a tool to read the value, and one to change it, which shows old and new value in `ConfirmationDialog` and does
  nothing without acceptance or without dialog support.
- Frontend, `settings/ai`: a section with the current value, the field and the history; hidden controls are not the
  protection, Core is.

### 5. Tests

| Area | Cases |
|---|---|
| AI Engine | Incomplete with and without usage; status unchanged; investigation reserve |
| Core | Resolution order; range; operator; wrong subject, issuer, delegation, project owner, no enrollment; agent with switch off and on; stale value; history |
| MCP | Accepted, declined, timed out, no dialog support |
| Frontend | Display, save, refusal |

Run one suite at a time: backend `clean verify`, MCP, AI Engine `pytest`, frontend lint, tests and build.

### 6. Review and documentation

- An independent, read-only security review of the diff by the `security` subagent.
- `AGENTS.md` §15, `docs/architecture.md`, standalone `README.md`; then the implementation report.

## Acceptance criteria

1 and 2: step 1. 5 to 8: steps 2 to 4. **3 and 4 are not met by this pull request:** the measurement needs this release
on your installation, and the default changes afterwards in a separate, small change.

## Not in this plan

Commit, push, pull request and release need explicit authorization. Model and provider settings. Story 0326.
