# Story 0271 — Implementation Plan

**Proposed, not authorized.** It assumes the recommended options P1–P5. Each
step stays within the Java Core and the MCP adapter; there is no Python
change, migration or flag change.

## Step 1 — Typed semantic omission (D1)

- `SemanticRetrievalContextCollector`: add a `AdrCandidateDiscovery` record
  (`List<AdrCandidate> candidates`, `Omission omission`) and an `Omission`
  enum with the reasons listed in the Story. The flag-off case uses
  `DISABLED`, which is never surfaced (P2).
- `discoverAdrCandidates` returns `AdrCandidateDiscovery`. Each early return
  maps to one reason. `COVERAGE_REVISION_MISMATCH` carries the scope revision
  and the coverage target revision.
- Tests: one per reason (coverage absent, not complete, revision, model,
  space, chunker, guard, embedding empty, incompatible, exception, query
  failure); the existing candidate tests are adapted to the record.

## Step 2 — Surface both channels as warnings (D2)

- Collector diagnostics: add an optional default method on
  `RepositoryContextCollector`, `List<String> diagnostics(ContextRequest)`,
  or an equivalent per-request diagnostics sink. `RepositoryContextEngine`
  merges them into `RepositoryContext.warnings`, deduplicated and bounded.
  The choice between the two is an implementation decision, recorded in the
  report.
- `DocumentBodyCollector`:
  - semantic omission (except `DISABLED`) → `ADR_SEMANTIC_DISCOVERY_OMITTED:<REASON>`;
  - lexical omission → `ADR_LEXICAL_DISCOVERY_OMITTED:<REASON>`;
  - for `COVERAGE_REVISION_MISMATCH`, a structured diagnostic with
    `scopeRevision` and `coverageRevision`. It goes in
    `RepositoryContext` diagnostics, then contract metadata (an additive
    field, or warning detail if the contract has no structured slot; decided
    against `devlog-contracts`).
- Logs stay as they are. Warnings contain codes and SHAs only.
- Tests: unpinned scope ≠ coverage → warning and both SHAs; flag off → no
  warning; lexical omission → warning; a test asserting that no warning
  contains the question text.

## Step 3 — Guidance (D3)

- `DevLogStoryAgentTool`: extend the `revision` `@McpArg` description. A
  revision mentioned only in `question` or `guidance` is not used; without
  `revision`, a Story without a target commit analyses at the baseline
  analysis revision.
- `AGENTS.md` §15: add the same rule under Usage Rules.
- Test: `DevLogStoryAgentToolTest` asserts the description wording, as for
  `resume_embedding_quota` in Story 0270 A5.

## Step 4 — `get_engineering_context` question and revision (D4)

- Backend: `EngineeringContextController` accepts optional `question` and
  `revision` request parameters. When at least one is present, it calls
  `getCanonicalEngineeringContext(slug, intent, files, storyId, question, revision)`
  and returns `.context()`; otherwise the current call is unchanged.
  Validation: `revision` must be a 40- or 64-hex SHA, and `question` has a
  bounded length (reuse the Story Agent limit).
- MCP: `EngineeringContextTool` gains optional `question` and `revision`;
  `DevlogProjectContextClient` passes them as query parameters.
- Tests: controller (absent → unchanged path, present → canonical path,
  invalid SHA → 400); MCP tool and client; an integration test that a pinned
  question reaches ADR discovery (mocked collectors).

## Step 5 — Discovery channels (D5)

- `DocumentCandidate` gets a `Set<DiscoveryChannel>`
  (`STORY_RELATION`, `QUESTION_LEXICAL`, `QUESTION_SEMANTIC`). Lexical and
  semantic hits add their channel; merging a duplicate takes the union.
- The ADR evidence `extractionMetadata` gets `discoveryChannels` (sorted list).
- The RRF inputs, scores and `priorityComparator` are unchanged.
- Tests: lexical only, semantic only, both; RRF order identical to the
  current golden tests.

## Step 6 — Verification

1. Focused: `SemanticRetrievalContextCollectorTest`, `DocumentBodyCollectorTest`,
   `RepositoryContextEngineTest`, `EngineeringContextControllerWebMvcTest`,
   `EngineeringContextToolUnitTest`, `DevLogStoryAgentToolTest`.
2. Full: `./backend/mvnw -pl backend -am clean verify -B`,
   `./backend/mvnw -pl mcp-server -am verify -B`, `cd ai-engine && python -m pytest -q`
   (unchanged, to confirm).
3. Live, after merge, agent-driven (AC8): redeploy the backend with
   `phase-b-compose.sh` (backup and env diff first, image only) and the MCP
   jar with `deploy.py`. Then:
   - unpinned question → `ADR_SEMANTIC_DISCOVERY_OMITTED:COVERAGE_REVISION_MISMATCH`
     with `d5a12ce5` / `e38e7163` (or the current values);
   - same question pinned → semantic ADR candidates with
     `discoveryChannels ⊇ {QUESTION_SEMANTIC}`;
   - `get_engineering_context` with `question` and `revision` → ADR documents
     present.
   At most three query embeddings (Free tier, no billing).

## Migration and compatibility

- No database migration. No new flag.
- Contract changes are additive (warning codes, metadata key, optional query
  parameters). The projection vocabulary for `freshness.warnings` is an open
  list today; this is confirmed in Step 2.

## Test strategy summary

| AC | Covered by |
|---|---|
| 1 | Step 1 unit tests per reason |
| 2, 3, 4 | Step 2 collector and engine tests |
| 5 | Step 4 controller, MCP and integration tests |
| 6 | Step 5 candidate and fusion tests |
| 7 | Step 3 description test, `AGENTS.md` diff |
| 8 | Step 6 live check |
| 9 | Step 6 full suites |
