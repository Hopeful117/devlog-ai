# Story 0275 — Implementation Plan

**Proposed, not authorized.**

## Phase A — no provider call

### Step A1 — Held-out set v2

Draft 8 paraphrase and 4 negative questions (expected ADRs at `c51279f3`),
avoiding title words of their targets (same lint as Story 0272/0273), with no
overlap with earlier sets. Owner validation before anything is computed on
them. Lint test in `test_adr_retrieval_gold_set.py`.

### Step A2 — Matched-term information (D1)

`AdrDocumentDiscoveryIndex`: count distinct question terms per ADR while
scoring; `Hit(path, adrNumber, relevance, matchedTerms)`;
`SearchResult.questionTerms()`. Score and order unchanged (existing tests stay
green).

### Step A3 — Eligibility filter (D1, D2)

`DocumentBodyCollector`: when the request is question-driven and semantic
discovery completed, keep lexical hits with
`matchedTerms / questionTerms ≥ min-term-coverage`; otherwise keep all.
Story-relation candidates untouched. Property
`devlog.retrieval.adr-lexical.min-term-coverage` (0.5), Compose variable
`RETRIEVAL_ADR_LEXICAL_MIN_TERM_COVERAGE`.

Tests: below-threshold hit dropped with semantic on; kept with semantic
omitted; threshold 0 equals Story 0274; Story-relation ADR kept; one-term
question.

### Step A4 — Trace and harness (D3)

`AdrDiscoveryTrace`: full `lexical` unchanged, new `lexicalEligible` and
`lexicalCutoffApplied`; capture v2 optional fields. Harness: report both and
the eligible count; old captures load.

### Step A5 — Verification

Focused tests, then backend, MCP and AI Engine suites one at a time.

## Phase B — measuring run (separate authorization)

Deploy (backup, env diff, capture on), frozen 24 + held-out 8 + held-out v2
12 questions through `get_engineering_context(question, revision)`, harness,
D4 verdict, report `docs/evaluation/story-0275-adr-lexical-cutoff-report.md`,
capture off. Budget: 44 query embeddings.
