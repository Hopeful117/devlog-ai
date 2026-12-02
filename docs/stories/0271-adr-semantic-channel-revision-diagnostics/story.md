# Story 0271 — ADR Semantic Channel Revision Alignment and Diagnostics

## Status and workflow record

**DESIGN VALIDATED — 2026-12-02 by the human project owner**, with the
recommended options P1–P5 (D1–D5 as written). **Implementation ACCEPTED —
2026-12-02 by the human project owner.** Merged as `17f437a6` (PR #267); AC8
met live on 2026-12-02 (see the live validation record); completed in DevLog.

Prepared from `origin/main` at `e38e7163` (after Story 0270 was accepted).
Registered in DevLog (`COMPLETED`, base `e38e7163`, target `17f437a6`), UUID
`86915079-b5a4-49e3-80bc-fd17349471b3`. The Story closes residual gap **G10**, recorded during the Story 0270 Phase B
run (`../0270-controlled-free-tier-activation-adr-indexing/phase-b-execution-plan.md`
§10–§11).

## Epic

[Semantic Retrieval Provider Integration](../../epics/semantic-retrieval-provider-integration/epic.md)
(also explains anomaly A of
[Fiabiliser les reponses DevLog pour les agents](../../epics/agent-response-reliability/epic.md)).

## Problem

Story 0270 activated ADR semantic retrieval: 85 ADRs are indexed (244 chunks)
at revision `e38e7163`, and `RETRIEVAL_ADR_SEMANTIC_ENABLED=true`. In the
normal agent path, though, the channel returns nothing, **with no visible
reason**:

1. **Default revision.** `devlog_story_agent` without `revision` and without a
   Story that has a `targetCommit` resolves `ANALYSIS_TARGET_REVISION`. That
   is the target revision of the latest project-profile analysis (the
   baseline, `d5a12ce5` from 2026-11-28). This order comes from Story 0242:
   requested revision, then Story target, then analysis target, then current
   revision.
2. **Strict coverage check.** `SemanticRetrievalContextCollector.discoverAdrCandidates`
   requires the scope revision to equal the coverage target revision (plus
   `COMPLETE` status, the model, the vector space and the chunker version).
   Otherwise it returns an empty list. The check is correct: it prevents
   candidates from another revision.
3. **Silence.** Neither ADR channel reports why it is empty. The lexical
   channel (`AdrDocumentDiscoveryIndex.search`) has an `omissionReason` that is
   only logged. The semantic channel has no reason at all: seven different
   conditions return the same `List.of()`. The context contract and the Story
   Agent projection show `revisionConsistency=MISMATCH`, but nothing links
   that to the missing ADR channel.
4. **Tool asymmetry.** `get_engineering_context` (MCP and REST) carries no
   question or revision. It calls `EngineeringContextFacade.getEngineeringContext`
   (intent, files and Story only), while the facade's canonical path, used by
   the Story Agent, already accepts both and returns the same
   `EngineeringContext`.
   So the most direct context tool can never reach question-driven ADR
   discovery (lexical or semantic). The Story 0270 plan named it wrongly as
   the verification path.
5. **Lost provenance.** When both channels find the same ADR, RRF fusion keeps
   one candidate. The resulting evidence doesn't say which channel found it.
   This makes semantic contribution impossible to observe per candidate.
   ADR-085 §2 requires that deduplication not erase which discovery mode made
   a document eligible.

Live evidence (Story 0270 §10–§11): the same paraphrased question gave
0 embeddings and 0 ADRs unpinned, and 1 embedding with 4 ADRs pinned to
`e38e7163`. With the flag off, the pinned run gave 0 ADRs. All 4 came from the
semantic channel.

**Anomaly A** of the agent-response-reliability Epic ("requested revision
`4e0391d7`, analysed `d5a12ce5`, `ANALYSIS_TARGET_REVISION`, `MISMATCH`, cause
unknown") has the same mechanism. The revision was given only in natural
language guidance, not as the structured `revision` parameter, so the fallback
picked the baseline analysis revision.

## Goal

Make the ADR discovery channels' state observable and actionable by an agent,
without weakening revision pinning: an agent must be able to tell, from the
response alone, that ADR discovery was skipped, why, and which `revision`
would enable it.

## Design (proposed)

### D1 — Typed omission reasons for both ADR discovery channels

`discoverAdrCandidates` returns a result with candidates or a closed omission
reason: `QUESTION_ABSENT`, `REVISION_SCOPE_ABSENT`, `COVERAGE_ABSENT`,
`COVERAGE_NOT_COMPLETE`, `COVERAGE_REVISION_MISMATCH`,
`VECTOR_SPACE_MISMATCH` (model, space or chunker), `CONTENT_GUARD_BLOCKED`,
`QUERY_EMBEDDING_UNAVAILABLE`, `VECTOR_QUERY_FAILED`. The lexical
`omissionReason` is kept as it is.

### D2 — Reasons surfaced as context warnings, with an actionable hint

`DocumentBodyCollector` turns both channels' omissions into bounded warnings
on `RepositoryContext`, for example `ADR_SEMANTIC_DISCOVERY_OMITTED` with
reason `COVERAGE_REVISION_MISMATCH`. For `COVERAGE_REVISION_MISMATCH`, the
diagnostic carries the scope revision and the coverage revision (both commit
SHAs, no content). The warnings flow through the existing paths: the
`EngineeringContext` metadata warnings and the Story Agent `freshness.warnings`.
No question text, chunk text or matched content appears (Story 0270 D6).
The flag-off state (`adr-semantic.enabled=false`) is configuration, not an
anomaly, and produces no warning (P2).

### D3 — Revision precedence kept (Story 0242), guidance made explicit

The resolution order stays as Story 0242 defined it. The analysis target is
the revision at which the baseline profile and trusted knowledge were built,
and changing the default would silently move every unpinned analysis. Instead:

- the D2 hint names the revision that would enable the channel;
- the `devlog_story_agent` MCP description states that a revision mentioned
  only in `question` or `guidance` is not used, and that `revision` must be
  passed to pin it;
- `AGENTS.md` §15 gets the same rule.

Changing the default order is the alternative (P1).

### D4 — `get_engineering_context` gains optional `question` and `revision`

The MCP tool and `GET /api/v1/projects/{slug}/engineering-context` accept the
optional `question` and `revision`, passed to the existing
`EngineeringContextFacade` overloads. Without them, behaviour is unchanged.
This is a thin adapter change (ADR-067 D3: MCP and REST are adapters over the
same Java capability).

### D5 — Per-candidate discovery channels in evidence metadata

ADR document candidates record the channels that made them eligible:
`STORY_RELATION`, `QUESTION_LEXICAL`, `QUESTION_SEMANTIC`. The list is carried
into the evidence `extractionMetadata` (`discoveryChannels`). RRF fusion and
the ranking are unchanged; only provenance is added (ADR-085 §2). Similarity
never changes trust (ADR-080 D6).

## Out of scope

- Changing the revision precedence (unless P1 decides otherwise).
- Automatic baseline refresh or automatic re-indexing on a new revision.
- Indexing several revisions, or project-wide semantic retrieval.
- Anomalies B and C of the agent-response-reliability Epic.
- Retrieval quality evaluation (Epic item 6).

## Acceptance criteria

1. Each semantic-channel omission condition yields its typed reason (unit
   tests per condition; the existing candidate path is unchanged).
2. An unpinned question-driven Story Agent request whose scope revision differs
   from the ADR coverage revision returns the `ADR_SEMANTIC_DISCOVERY_OMITTED`
   warning with `COVERAGE_REVISION_MISMATCH`, the scope revision and the
   coverage revision. With the flag off, there is no warning.
3. A lexical omission is also surfaced as a warning with its existing reason.
4. No warning contains question text, document text or matched content.
5. `get_engineering_context` with `question` and `revision` triggers the
   question-driven ADR discovery at that revision. Without them, the
   response is identical to today's (regression test on the contract).
6. ADR evidence carries `discoveryChannels`. An ADR found by both channels
   lists both; fusion order is unchanged (existing RRF tests stay green).
7. The `devlog_story_agent` description and `AGENTS.md` §15 state the
   structured `revision` rule.
8. Live check after deployment, agent-driven: an unpinned request shows the
   D2 warning; the same request with the hinted revision returns semantic ADR
   candidates with `discoveryChannels` containing `QUESTION_SEMANTIC`.
9. The Backend, MCP and AI Engine suites stay green.

## Decision points

- **P1:** keep the Story 0242 revision precedence and make the mismatch
  visible (D3). *Recommended.* Alternative: when there is no pin and no Story
  target, prefer the source's current revision or the ADR coverage revision.
  That reopens Story 0242 and moves every unpinned analysis.
- **P2:** no warning when the ADR semantic flag is off. *Recommended:* it is a
  configured state, not an anomaly.
- **P3:** include D4 (`question` and `revision` on `get_engineering_context`).
  *Recommended:* a thin adapter change that closes the tool asymmetry found in
  Story 0270.
- **P4:** include D5 (per-candidate channels). *Recommended:* it makes semantic
  contribution measurable, and Epic item 6 (evaluation) depends on it.
- **P5:** add a cross-reference on anomaly A in the agent-response-reliability
  Epic once this Story is accepted. *Recommended*, without changing that
  Epic's other items.

## Governing decisions

- ADR-063 (context retrieval and composition), ADR-067 D1/D3 (Core authority,
  adapters), ADR-080 D6, D7, D13, D14, ADR-085 §2–§3.
- Story 0242 (revision pinning and resolution order), Story 0270 (activation,
  content guard D6, gap G10).
- Project rule: every procedure must be fully agent-drivable.

## Implementation and validation record (2026-12-02)

Implemented as designed (D1–D5, P1–P5), in the Java Core and the MCP adapter
only. There is no Python change, migration or flag change.

- **D1.** `SemanticRetrievalContextCollector.discoverAdrCandidatesWithDiagnostics`
  returns `AdrCandidateDiscovery` (candidates, or an `AdrOmission` reason).
  `COVERAGE_REVISION_MISMATCH` carries the scope and coverage revisions.
  `discoverAdrCandidates` keeps its signature and delegates.
- **D2.** `RepositoryContextCollector.collectWithDiagnostics` (a default
  method; collectors without diagnostics are unchanged).
  `RepositoryContextEngine` merges collector warnings into
  `RepositoryContext.warnings`, de-duplicated and bounded at 8; a test double
  returning `null` falls back to `collect`. `DocumentBodyCollector` emits
  `ADR_SEMANTIC_DISCOVERY_OMITTED:<REASON>` (for a revision mismatch, with
  `:scopeRevision=<sha>:coverageRevision=<sha>`) and
  `ADR_LEXICAL_DISCOVERY_OMITTED:<REASON>`. Codes are restricted to
  `[A-Za-z0-9_]` and 64 characters; `DISABLED` gives no warning (P2). The
  warnings reach the contract `metadata.warnings` and the Story Agent
  projection through the existing paths.
- **D3.** The `devlog_story_agent` `revision` description and `AGENTS.md` §15
  rule 8 state the structured pinning rule. The Story 0242 precedence is
  unchanged (P1).
- **D4.** `GET …/engineering-context` accepts optional `question` (≤ 2000
  characters) and `revision` (40- or 64-hex SHA, else 400). Either one routes
  to `getCanonicalEngineeringContext(…).projection()`; without them, the
  existing call is unchanged. MCP `get_engineering_context` gains both
  arguments, through `DevlogProjectContextClient.getEngineeringContextAuthenticatedWithQuestion`.
- **D5.** ADR evidence carries `discoveryChannels`
  (`STORY_RELATION`, `QUESTION_LEXICAL`, `QUESTION_SEMANTIC`, in that order),
  derived from the existing lexical and semantic reference lists. RRF inputs
  and ranking are unchanged.

Tests:

| AC | Test |
|---|---|
| 1 | `SemanticAdrCandidateOmissionTest` (9 tests, new): one per reason, mismatch carries both revisions with no provider call, the success path has no omission, and the legacy method returns the same candidates. |
| 2, 4 | `DocumentBodyCollectorTest.semanticRevisionMismatchIsReportedAsContentFreeWarningWithBothRevisions`, `disabledSemanticChannelProducesNoWarning`, `warningCodesAreSanitizedAndBounded`. |
| 2 | `RepositoryContextEngineTest.collectorDiagnosticsReachContextWarningsDeduplicatedAndBounded`. |
| 3 | `DocumentBodyCollectorTest.lexicalOmissionIsReportedAsWarning`. |
| 5 | `EngineeringContextControllerWebMvcTest` (4 new tests: unchanged path, canonical path with both, question alone, 400 on invalid SHA or overlong question); `EngineeringContextToolUnitTest` (3 new tests, including the description). |
| 6 | `DocumentBodyCollectorTest.fusesLexicalAndSemanticAdrRanksBeforeApplyingFiveDocumentCap` (now also asserts channels; fusion assertions unchanged). |
| 7 | `DevLogStoryAgentToolTest.revisionArgumentStatesTheStructuredPinningRule`; `AGENTS.md` diff. |

Full suites:

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,241 tests,
  0 failures, 0 errors, 2 skipped**; all JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **190 tests,
  0 failures**; coverage checks met.
- AI Engine `python -m pytest -q` (no change on this side): **1,113 passed**,
  0 failed.

Not validated: **AC8, the live check**. After merge, the agent redeploys the
backend (`phase-b-compose.sh`, backup and env diff first) and the MCP jar
(`deploy.py`), then runs the three checks of the implementation plan, Step 6
(at most three query embeddings).

## Live validation record — AC8 (2026-12-02, agent-driven)

- **Deployment.** PR #267 merged as `17f437a6`. Verified `pg_dump` before the
  change (60 of 60 tables, 0 errors; `devlog_ai-pre-0271-*.dump`). The
  environment diff showed no variable change, only the backend image
  (`main-17f437a6`, built from a deploy worktree at the merge commit). Only
  the backend was recreated; it started with no error. The MCP jar was
  hot-reloaded with `deploy.py --build 17f437a6`: `COMPLETED`, 37 tools,
  no rollback, no reconnection. The AI Engine (`main-e38e7163`), Postgres,
  the frontend and Keycloak were not touched. Flags unchanged: ADR semantic
  on, project-wide semantic off.
- **Automatic re-index.** The merge synced the source to `17f437a6` and opened
  ADR generation `a32b7296…`. It completed with 85 of 85 ADRs and 244 of 244
  chunks and **0 provider calls** (ADRs unchanged, chunks reused).

| Check | Request | Result | Gemini calls |
|---|---|---|---|
| 1 | `devlog_story_agent`, unpinned, during the re-index | `ADR_SEMANTIC_DISCOVERY_OMITTED:COVERAGE_NOT_COMPLETE` in `freshness.warnings` | 0 |
| 2 | same question, unpinned, coverage `COMPLETE` at `17f437a6` | `ADR_SEMANTIC_DISCOVERY_OMITTED:COVERAGE_REVISION_MISMATCH:scopeRevision=d5a12ce5…:coverageRevision=17f437a6…` | 0 |
| 3 | same question, `revision=17f437a6` (the hinted coverage revision) | no omission warning; `REQUESTED_REVISION`, `CONSISTENT`; ADR-010 and ADR-015 with `discoveryChannels=QUESTION_LEXICAL,QUESTION_SEMANTIC` (read from the task snapshot) | 1 (200) |
| 4 | `get_engineering_context` with `question` and `revision` | query embedding made during the call, so question-driven ADR discovery ran; the evidence list is not visible because the MCP response was size-truncated (`RESPONSE_SIZE_TRUNCATED`, existing bound) | 1 (200) |

Total: 2 query embeddings (Free tier). No question text appears in any
warning.

**AC8: met**, with one limitation: for check 4 the ADR documents themselves
are hidden by the existing MCP response size bound. Check 1 also showed a
case the design did not list explicitly: the warning correctly explains an
index still rebuilding after a merge.

Observation, out of scope: the MCP client of this session kept the old
`get_engineering_context` schema after the hot reload, but the new arguments
were still forwarded and accepted by the server.
