# Story 0272 — ADR Hybrid Retrieval Functional Evaluation

## Status and workflow record

**DESIGN VALIDATED — 2026-12-02 by the human project owner**, with the
recommended options P1–P5 (D1–D5 as written). Phase A accepted on
2026-12-02 (gold set validated and frozen, capture v2, harness); Phase B run
on 2026-12-02 under the owner's authorization. **Story ACCEPTED — 2026-12-02
by the human project owner**, with the pre-registered verdict
`LEXICAL_SUFFICIENT` recorded and the composition bottleneck (lexical
discovery ranking the whole corpus, 1–2 ADR bodies admitted) documented as the
finding. AC1–AC6 met.

Registered in DevLog (`COMPLETED`, base `4495af4f`, target `8d222f4c`), UUID
`d2954fab-1335-4321-95dd-5537d4c425e9`. Prepared from `origin/main` at `4495af4f` (Stories 0270 and 0271 accepted and
merged). Last item of the
[Semantic Retrieval Provider Integration](../../epics/semantic-retrieval-provider-integration/epic.md)
Epic.

## Problem

ADR semantic retrieval is live: 85 ADRs are indexed in the Gemini vector space,
the channel is fused with lexical discovery by RRF, and each ADR now records
which channels found it (`discoveryChannels`, Story 0271). **Its value has
never been measured on real data.**

- The Story 0270/0271 checks used one paraphrased question. They show the
  channel works, not that it improves retrieval in general.
- The Story 0177 harness (`ai-engine/evaluations/hybrid_retrieval.py`) runs on
  hand-made fixtures. The Story 0206 "live" captures are synthetic
  (`revision="rev-0206"`, 4–6 candidates each); no real capture exists.
- The live capture (`RetrievalCaptureService`, Story 0206) cannot measure the
  ADR channel:
  - it records the intent objective, not the question;
  - its `condition` follows the project-wide flag, not the ADR flag;
  - the harness separates channels by `sourceType=SEMANTIC_RETRIEVAL`, but ADR
    semantic hits are emitted as `REPOSITORY_DOCUMENT`;
  - it records neither the per-channel ADR rankings nor the omission warnings;
  - it writes files inside the backend container.
- The retrieval bounds (`max-distance=0.4`, `max-results=10`, admission cap
  of 5 documents, RRF k=60) were never checked against real ADR queries.

## Goal

Produce a measured, reproducible answer to: **does ADR semantic retrieval
improve ADR recall over lexical retrieval alone, without adding unacceptable
noise, and are the current bounds right?** The outcome is a recommendation:
`KEEP_HYBRID`, `LEXICAL_SUFFICIENT` or `TUNE_BOUNDS` (with the bound to change,
for a later Story). Any of the three is a valid result: the goal is
measurement, not a predetermined answer (as in Story 0206).

## Design (proposed)

### D1 — Gold question set, frozen and human-validated before any run

A versioned corpus under `ai-engine/evaluations/scenarios/story-0272-adr-retrieval-v1/`:

- **Paraphrase questions (12):** they avoid the vocabulary of the target ADRs
  (the vocabulary-gap case semantic retrieval is meant for).
- **Keyword questions (8):** they use ADR titles or identifiers (the lexical
  control; semantic must not make them worse).
- **Negative questions (4):** no ADR answers them (they measure noise and
  false positives).

Each question lists its expected ADR paths. The agent drafts the set from the
ADR corpus; **the human owner validates the oracle** before any live run
(ADR-006: AI output is not trusted knowledge). The validated set is frozen by
a SHA-256 digest recorded in the Story. No question text contains secrets or
personal data (Story 0270 content guard D6 applies anyway).

### D2 — One live run gives all three conditions (capture protocol v2)

Instead of toggling flags and redeploying for each condition, one run with ADR
semantic retrieval on records, per question:

- the lexical ADR ranking (`AdrDocumentDiscoveryIndex` order);
- the semantic ADR ranking (with cosine distances);
- the fused order and the 5 admitted documents;
- the ADR discovery warnings (Story 0271) and the query-embedding latency.

The harness then derives offline: **LEXICAL** (the lexical ranking alone, cut
at 5), **SEMANTIC** (the semantic ranking alone, cut at 5) and **HYBRID** (the
actual admitted set). One query embedding per question, no extra provider
call per condition.

Capture changes (`RetrievalCaptureService`, protocol
`story-0272-adr-capture/v2`, additive; v1 stays readable):

- record the request question (not the intent objective) when present;
- record `adrDiscovery` (the three rankings, references and distances only, no
  text) supplied by `DocumentBodyCollector` through the Story 0271 collector
  result;
- `condition` reflects the ADR flag;
- the output directory is configurable to a host-mounted path in the local
  overlay (agent-readable, never committed raw).

Capture stays off by default (`RETRIEVAL_CAPTURE_ENABLED=false`) and never
changes production behaviour.

### D3 — Agent-driven run through `get_engineering_context`

The run uses `get_engineering_context(question, revision)` (Story 0271 D4):
no LLM generation, only context construction plus one query embedding. The
agent pins the revision of the `COMPLETE` ADR coverage (re-index first if
`main` moved, 0 provider calls when ADRs are unchanged). Questions are sent
sequentially with at least 1 s between them (below the 30K TPM limit observed
in Story 0270). Budget: **24 query embeddings** for the run, at most **48**
including one repeat for a reproducibility check.

### D4 — Pre-registered metrics and decision rule

Metrics per condition and per question class: recall@5, MRR, noise (admitted
ADRs not expected), negative-question false positives, semantic-only and
lexical-only contributions (expected ADRs found by one channel only),
distance distribution of expected vs unexpected semantic hits, query-embedding
latency.

Decision rule, fixed before the run:

- `KEEP_HYBRID` if HYBRID recall@5 on paraphrase questions is at least
  **15 points** above LEXICAL, noise does not rise by more than **15 %**, and
  keyword-question recall@5 does not drop;
- `LEXICAL_SUFFICIENT` if the paraphrase gain is below 5 points;
- `TUNE_BOUNDS` otherwise, or if the distance distribution shows the
  0.4 cut-off excludes expected ADRs or admits noise; the report names the
  bound and the evidence.

### D5 — Report

`docs/evaluation/story-0272-adr-hybrid-retrieval-report.md`: per-class and
per-question tables, the recommendation, the oracle digest, revision, vector
space, budgets used, and the limits of the measurement (24 questions, one
corpus, one model). Raw captures are reduced to references, ranks and
distances before being committed.

## Out of scope

- Changing retrieval bounds, fusion or ranking (a later Story, if
  `TUNE_BOUNDS`).
- Enabling project-wide semantic retrieval, or indexing anything beyond ADRs.
- Evaluating LLM answer quality (Story Agent outputs).
- Paid tier, billing, or any provider other than the configured Gemini Free
  tier.
- Fixing the residual gaps (G6–G10) or the unknown-revision HTTP 500 found
  during preflight (recorded below).

## Acceptance criteria

1. The gold set (24 questions, three classes) exists, is validated by the human
   owner, and its digest is recorded before any live run.
2. Capture protocol v2 records the question, the three ADR rankings, the
   admitted set and the warnings, with no document text; capture remains off
   by default and has no effect when off (tests).
3. The harness computes LEXICAL, SEMANTIC and HYBRID from a v2 capture
   deterministically; v1 captures still load (tests on fixtures).
4. The live run is agent-driven, pinned to a `COMPLETE` coverage revision,
   within the provider-call budget, with quota state recorded before and
   after.
5. The report applies the pre-registered decision rule and gives one of the
   three recommendations with its evidence.
6. Backend, MCP and AI Engine suites stay green.

## Decision points

- **P1:** derive the three conditions from one run (D2). *Recommended:* one
  query embedding per question, no flag toggling, same corpus and revision
  for every condition. Alternative: three runs with flags toggled (three times
  the redeploys, and conditions measured at different moments).
- **P2:** the agent drafts the gold set and the human owner validates it (D1).
  *Recommended:* the oracle is trusted only after human validation.
- **P3:** thresholds as in D4 (15 points recall gain, 15 % noise ceiling, no
  keyword regression). *Recommended*; the 15 % noise ceiling is the Story
  0206 criterion.
- **P4:** extend the existing capture and harness (Story 0206/0177) rather
  than add an evaluation endpoint. *Recommended:* it follows the ADR-066
  evaluation storage contract and adds no production API. Alternative: a
  read-only admin endpoint returning the rankings directly (simpler to run,
  but new production surface).
- **P5:** split into Phase A (gold set, capture v2, harness; no live call) and
  Phase B (live run and report, separately authorized). *Recommended*, as in
  Story 0270.

## Preflight findings recorded for later

- `devlog_story_agent` with a revision that is not a commit of the source
  returns **HTTP 500** instead of a client error (`IllegalArgumentException`
  in `RepositoryContextAdapter.resolveRevisionScope` reaches the generic
  handler).
- ADR coverage is pinned to an exact revision. Any merge, even docs-only, moves
  `main` past the coverage until the next sync re-indexes it (0 provider calls
  when ADRs are unchanged). Story 0271's warning makes this visible.

## Governing decisions

- ADR-006 (trust), ADR-066 (replayable evaluation harness), ADR-080
  (D4, D6, D7, D8, D13, D14), ADR-085.
- Stories 0177 and 0206 (harness and capture), 0270 (activation, budgets,
  content guard), 0271 (warnings, `discoveryChannels`,
  `get_engineering_context` question and revision).
- Epic invariants 5–7: lexical stays the fallback; no Story alone authorizes a
  live call.

## Phase A implementation record (2026-12-02)

Implemented as designed (D1–D5, P1–P5), with no provider call, no migration and
no flag change.

- **A1 — Gold set draft.**
  `ai-engine/evaluations/scenarios/story-0272-adr-retrieval-v1/manifest.json`:
  12 paraphrase, 8 keyword and 4 negative questions. **Validated as the oracle
  by the human project owner on 2026-12-02** (status `OWNER_VALIDATED`, no
  change to questions or expected ADRs). Frozen digest (SHA-256)
  `9df6359a9ffcae17b1d01e04765c8f196a678e4c55895d4393ecb7e2d1123877`. The title-overlap lint
  caught three paraphrases reusing a target title word (ADR-062, ADR-079,
  ADR-051); they were reworded.
- **A2 — Capture protocol v2.** `AdrDiscoveryTrace` (lexical paths, semantic
  paths with distances, fused order, admitted ADRs; no text) is built by
  `DocumentBodyCollector` for question-driven requests and returned in
  `CollectionResult`. `RepositoryContextEngine` passes it, with the request
  question (the intent objective otherwise), to `RetrievalCaptureService`,
  which writes `story-0272-adr-capture/v2` (`CaptureRecordV2`: v1 fields,
  `adrDiscovery`, `adrWarnings`; `condition` from the ADR flag). Without a
  trace, the v1 record is written unchanged. Capture stays off by default.
- **A3 — Harness.** `ai-engine/evaluations/adr_retrieval.py`: loads the gold
  set and v2 captures (v1 files are skipped), requires exactly one capture per
  question at the pinned revision, derives LEXICAL, SEMANTIC and HYBRID,
  computes recall@5, MRR, noise, negative false positives, channel-only
  contributions, distance distributions and latency, applies the D4 rule, and
  writes JSON and a Markdown table (CLI `python -m evaluations.adr_retrieval`).

Implementation-level decisions:

- The trace is built for every question-driven request, not only when capture
  is on (the plan said "only when capture is enabled"). It reuses lists the
  collector already holds; with capture off it is dropped and nothing is
  written. This avoids coupling the collector to the capture flag.
- "Noise does not rise by more than 15 %" is applied as **15 percentage
  points** of mean noise rate (hybrid minus lexical), so that a lexical noise
  of 0 does not make the ratio undefined. The paraphrase gain and keyword drop
  are percentage points as well.

Tests:

| AC | Test |
|---|---|
| 1 | `test_adr_retrieval_gold_set.py` (5): schema and class counts, existing paths, negatives empty, paraphrase title-overlap rule, keyword vocabulary, content guard. The owner validation gate remains open. |
| 2 | `RetrievalCaptureServiceTest` (4 new): v2 content and no text, ADR flag drives `condition`, v1 unchanged without a trace, disabled capture ignores the trace. `DocumentBodyCollectorTest` (2 new): trace content; no trace for a Story-only request. `RepositoryContextEngineTest` (1 new): the capture receives the request question and the trace. |
| 3 | `test_adr_retrieval_evaluation.py` (11): each recommendation branch, determinism and Markdown, rejection of wrong revision, unknown, duplicate or missing captures, v1 files ignored, CLI outputs, real gold set loads. |

Full suites (run one at a time):

- Backend `./backend/mvnw -pl backend -am clean verify -B`: **2,248 tests,
  0 failures, 0 errors, 2 skipped**; all JaCoCo checks met.
- MCP `./backend/mvnw -pl mcp-server -am verify -B`: **190 tests,
  0 failures**; coverage checks met.
- AI Engine `pytest -q`: **1,129 passed**, 0 failed.

AC1 met (gold set validated and frozen). Open gate: the **separate
authorization of Phase B** (live run and report, AC4–AC5).

## Phase B run log (2026-12-02, agent-driven, owner-authorized)

- **Deployment.** Backend built at `8d222f4c` (PR #269 merge). Verified
  `pg_dump` (60/60 tables, 0 errors). Environment diff limited to the backend
  image, `RETRIEVAL_CAPTURE_ENABLED=true` and
  `RETRIEVAL_CAPTURE_OUTPUT_DIR=/captures`, with a host bind mount in the
  local overlay only. AI Engine, Postgres, frontend and Keycloak untouched.
- **Coverage.** The merge triggered re-index generation `2e7378f3…` at
  `8d222f4c`: `COMPLETE`, 85/85 ADRs, 244/244 chunks, **0 provider calls**.
- **Run (05:42–05:47Z).** 24 gold questions through
  `get_engineering_context(question, revision=8d222f4c)`, sequentially:
  24 v2 captures, **24 query embeddings, all HTTP 200**, quota `AVAILABLE`
  before and after, no suspension.
- **Clean-up.** Capture turned off (`RETRIEVAL_CAPTURE_ENABLED=false`, mount
  removed), backend redeployed, started with no error.
- **Artifacts.** Reduced captures (paths, ranks, distances; no document text)
  in `ai-engine/evaluations/captures/story-0272-run1/`; result
  `ai-engine/evaluations/results/story-0272-adr-retrieval-run1.json`; report
  `docs/evaluation/story-0272-adr-hybrid-retrieval-report.md`. The harness
  re-run on the reduced captures gives an identical summary.

**Outcome.** Pre-registered verdict **`LEXICAL_SUFFICIENT`** (paraphrase recall
gain −8.3 points). The data show why the rule's premise failed: the semantic
channel alone reaches recall@5 0.94 and first-result accuracy 11/12 on
paraphrases (lexical 0.38 and 1/12), but the hybrid composition loses it —
lexical discovery ranks all 85 ADRs, compressing RRF, and only 1–2 ADR bodies
fit the document budget. The measured bottleneck is composition, not
retrieval quality (see the report). AC4 and AC5 met; the interpretation and
any follow-up are for the owner to decide.
