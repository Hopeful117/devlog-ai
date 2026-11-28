# Story 0259 — Implementation Report

## Status

**ACCEPTED — 2026-11-28.**

Provider-free implementation was authorized on 2026-11-28. The human project
owner accepted the implementation, contract clarification and local validation
on 2026-11-28. This does not authorize Gate 5.

## Human Acceptance

The human explicitly accepted Story 0259 and its 10/10 criteria, including the
full-obtained-content digest clarification and all recorded local provider-free
validation results. No live validation or historical reclassification is
authorized or implied.

Accepted reservations:

- Global DevLog availability of local Story ID `0259` was not checked offline;
  verify before registration or remote integration.
- Migration V97 compatibility against migrations on other branches remains to
  be checked before integrating onto a newer branch; do not renumber it here.
- No live provider, deployed MCP/Core stack, or Gate 5 validation was performed.

## Result

Q1 grounding now resolves citations only through a unique successful,
delivered tool result for the exact canonical reference and content. It checks
line-suffix/structured-locator agreement, obtained-range containment, exact
excerpt containment, frozen source revision, authorization, and content digest
as separate conditions. Under the human clarification recorded below, the
digest covers the entire tool-returned content and is verified before
deterministic range extraction; no per-range digest is added. Returned range
metadata is checked against the recorded read request and the returned content
line count. Runtime revision is not substituted for source revision. Raw
observation replay retains the evidence and tool provenance needed to reproduce
the grounding decision.

## Human Contract Clarification

On 2026-11-28, the human project owner confirmed that the evidence digest covers
the complete content returned by the tool; a separate digest for each cited
range is not required. The review observation is treated as a contract
clarification, not as an established major defect. Metadata consistency, range
containment, verified-content extraction, and excerpt checks remain independent
requirements.

## Acceptance-Criteria Evidence

| Criterion | Evidence |
|---|---|
| AC-1 — exact authorized file and observed result | `_tool_result_provenance`/`_q1_citation_source` path and successful delivered tool-ledger checks; positive and unobserved-reference tests |
| AC-2 — suffix and structured locator agreement | Q1 mismatched-reference/locator tests in `test_comparative_baseline_v4.py` |
| AC-3 — complete obtained-range containment | Range boundary and out-of-range grounding tests |
| AC-4 — source revision is pinned independently from runtime | Revision-mismatch tests and Q1 B binding; campaign tests preserve source/runtime identity distinction |
| AC-5 — nonempty exact excerpt in cited range | Exact excerpt positive test, excerpt-outside-range regression, and deterministic line extraction |
| AC-6 — full-content digest and authorization are independent | `test_q1_grounding_separately_enforces_excerpt_authorization_and_digest`; missing and unchanged-digest/altered-content regressions |
| AC-7 — missing or ambiguous provenance fails closed | Missing/duplicate tool result provenance tests |
| AC-8 — positive and negative citation cases | `test_comparative_baseline_v4.py`, including canonical path, range, request/result metadata consistency, revision, authorization, missing/invalid digest, and excerpt cases |
| AC-9 — deterministic raw replay | `test_binding_runs_native_v4_and_reads_real_q1_snapshot` replays the Q1 native output with zero provider/network calls |
| AC-10 — frozen benchmark and historical classifications unchanged | Campaign manifest, B config, benchmark/oracle files, and Gate 4 report have no diff from HEAD; no historical artifact was rewritten |

## Validation

| Command | Result |
|---|---|
| `ai-engine/.venv/bin/python -m pytest ai-engine/tests/test_comparative_baseline_v4.py ai-engine/tests/test_devlog_ai_q1_b_binding.py` | 86 passed |
| Provider-free A/B/C integration simulation | PASS; zero external provider/network calls; Core trace projection is used for A/C |
| `ai-engine/.venv/bin/python -m pytest ai-engine/tests` | 994 passed |
| `./mvnw -o test` (backend) | BUILD SUCCESS; 1,993 tests, 0 failures/errors/skips |
| `./mvnw -o test` (MCP Server) | BUILD SUCCESS; 173 tests, 0 failures/errors/skips (including the final Story 0258 MCP trace-tool regressions) |
| `git diff --check` | PASS |

The earlier full AI Engine run exposed one stale test expectation for the new
authenticated trace-read call. That expectation was corrected and the full
suite passed 991/991. After the human contract clarification and its three new
regression tests, the focused Q1 suite passed 86/86 and the complete suite
passed 994/994.

## Boundaries and Remaining Gates

- The frozen manifest, accepted oracle, and historical Gate 4 observations
  were not changed or reclassified.
- During implementation and validation, no provider call, live run, Gate 5,
  push, or merge was performed. The authorized local acceptance commits follow
  this report.
- Human acceptance was recorded on 2026-11-28. The earlier causal contribution
  of the old resolver to Gate 4 remains unestablished.
