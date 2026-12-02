# Story 0274 — Implementation Plan

**Proposed, not authorized.**

## Phase A — no provider call

### Step A1 — Explicit story scope (D1)

- Add the requested Story identity to `ContextRequest` (nullable; existing
  constructors keep `null`), set by `RepositoryContextAdapter` from the
  resolved `storyId`, carried by `RepositoryContextEngine`.
- `DocumentBodyCollector`: main Story = the scoped Story only; no scope → no
  main Story and no Story-reference expansion.
- Tests: question-only request with several Stories admits ADRs only;
  story-scoped request unchanged (16,000-character Story admitted whole);
  single-Story project without `storyId` admits no Story.

### Step A2 — Fair share (D2)

- `admitWithinBudget`: for non-main candidates,
  `limit = min(maxPerDocument, remaining / candidatesLeft)`.
- Tests: five large ADRs all admitted truncated within 25,000; a short ADR
  passes its share on; total never exceeded; admission reasons unchanged;
  semantic floor test still green.

### Step A3 — Verification

Focused tests, then backend, MCP and AI Engine suites one at a time
(`MAVEN_OPTS=-Xmx768m`).

## Phase B — measuring run (separate authorization)

1. Merge Phase A; redeploy the backend (backup, env diff), capture on in the
   local overlay only.
2. ADR coverage `COMPLETE` at the merge revision (expected 0 provider calls).
3. Frozen (24) and held-out (8) questions through
   `get_engineering_context(question, revision)`, sequentially.
4. Harness, D4 rule, report
   `docs/evaluation/story-0274-adr-document-budget-report.md`, reduced
   captures.
5. Capture off, redeploy, record the quota.

Budget: 32 query embeddings, Gemini Free tier.

## Test strategy

| AC | Covered by |
|---|---|
| 1 | A1 collector test |
| 2 | A1 regression test |
| 3 | A2 tests |
| 4 | Existing trace and capture tests |
| 5 | A3 suites |
| 6 | Phase B report |
