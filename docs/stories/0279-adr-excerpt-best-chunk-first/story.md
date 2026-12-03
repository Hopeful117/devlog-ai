# Story 0279 — ADR Excerpt Best Chunk First

## Status and workflow record

**DESIGN VALIDATED — 2026-12-03 by the human project owner.**

- D1–D4 are validated as written.
- Q1 and Q2 take the recommended answers: near-tie threshold 0.007, with a
  negative value as the kill switch; Phase B covers 85 questions.
- Phase A was authorized on 2026-12-03.
- **Phase A accepted — 2026-12-03 by the human project owner.**
- Phase B was authorized on 2026-12-03 and run the same day; **D4 met**
  (see the Phase B run log).
- **STORY ACCEPTED — 2026-12-03 by the human project owner.**

- Registered in DevLog, UUID `b78ba24d-dc6d-44a0-8fa2-3096779ffd5b`.
- Prepared on `claude/story-0279-adr-excerpt-split` from `origin/main` at
  `8c3fdc2e` (Story 0278 merged and accepted).
- Owner choice of target, 2026-12-03: delivered sections, in the
  [Semantic Retrieval Provider Integration](../../epics/semantic-retrieval-provider-integration/epic.md)
  Epic.
- Rule S4 was chosen by the owner after the held-out v5 measurement (D3
  below), applying a decision rule fixed before that run.
- DevLog preflight and repository evidence:
  [repository-analysis.md](repository-analysis.md).

## Problem

Story 0277 D1 is live. When chunk 0 is among the semantic hits of an admitted
oversized ADR:

- the prefix up to the end of chunk 0 is served **first**;
- every other matched chunk only gets what remains of the share.

When chunk 0 is only the **second** hit, the best-matching later chunk often
gets nothing usable. Story 0277 recorded this loss (T03, T06, T09) and kept
D1 by owner decision. Neither D1 nor the Story 0276 rule (R0) dominates:

- R0 drops the prefix, so it loses V05 and T13;
- D1 loses T02, T03, T06 and T09.

## Evidence

Section delivered@5, replayed exactly from live captures (no provider call
for the replay).

| Set | Pairs | D1 (live) | R0 | S2 | **S4** |
|---|---|---|---|---|---|
| Diagnosis: frozen + held-out v2 + held-out v3 (Story 0278 run) | 38 | 23 | 25 | 25 | **27** |
| Held-out v4 sections (new gold, Story 0278 run) | 13 | 12 | 12 | 12 | **12** |
| **Held-out v5** (new questions on late sections, live run at `8c3fdc2e`) | 16 | 5 | 9 | 9 | **9** |

Rules compared:

- **S2:** when chunk 0 is a valid hit but not the best, serve the Status
  header and the best chunk first, then the other chunks in rank order. What
  remains extends the opening range up to the end of chunk 0.
- **S4:** S2, except when chunk 0 is *near-tied* with the best hit, i.e.
  `distance(chunk 0) − distance(best) ≤ 0.007`; then D1 applies unchanged.

What separates the cases is the distance gap:

| Pair | Gap | Section location | Best rule |
|---|---|---|---|
| V05 | 0.0038 | prefix | D1 |
| T13 | 0.0059 | prefix | D1 |
| T09 | 0.0088 | best chunk | best chunk first |
| T06 | 0.029 | best chunk | best chunk first |
| T03 | 0.033 | best chunk | best chunk first |
| T02 | 0.045 | best chunk | best chunk first |

Held-out v5 shows the cost of D1 on fresh questions. It fails all 5 pairs
where chunk 0 is the second hit; S2 and S4 recover 4 of them.

**Limits of the evidence:**

- No v5 pair falls under the 0.007 threshold (the closest is Z02 at 0.0083),
  so the near-tie branch rests only on V05 and T13.
- The threshold works between 0.006 and 0.0087 on the diagnosis sets.
- v4 has no chunk-0-second case.

## Decisions proposed

### D1 — Best chunk first unless chunk 0 is near-tied (S4)

In `AdrExcerptBuilder.build`, for an oversized ADR with hash-verified hits:

- **Chunk 0 absent, or chunk 0 the best valid hit:** unchanged (Story 0276
  and Story 0277 D1).
- **Chunk 0 valid but not the best, and gap ≤ near-tie threshold:**
  unchanged Story 0277 D1 (prefix first, document order).
- **Chunk 0 valid but not the best, and gap > threshold:**
  - the excerpt opens with the Status header;
  - the budget goes to the other matched chunks in rank order (best first),
    as in Story 0276;
  - any remainder extends the opening range, from the header end toward the
    end of chunk 0;
  - ranges are emitted in document order with the existing separators.

Unchanged:

- hash verification (ADR-080 D14);
- `MAX_HEADER_CHARACTERS` and `MIN_CHUNK_CHARACTERS`;
- the `EXCERPT:chunks=` reason; chunk 0 is listed only if its range extends
  past the header;
- status `TRUNCATED` and admission `ADMITTED_EXCERPT`;
- the fair share (Story 0274), slots, admission order and fusion
  (Story 0278).

Configuration:

- `devlog.retrieval.adr-excerpt.near-tie-distance`, default **0.007**;
- Compose `RETRIEVAL_ADR_EXCERPT_NEAR_TIE_DISTANCE`.

The distance comes from the existing `ChunkHit.distance`; there is no index
or query change. A negative value disables the best-first branch and restores
Story 0277 D1 exactly.

### D2 — Exact replay

- `adr_sections.py` gains a variant **S4**, mirroring the Java allocation
  (separators included).
- R0 and D1 are kept, so that one capture yields every rule.
- Captures already carry chunk distances and ranges; the capture protocol is
  unchanged.
- The live run must show 0 replay mismatches between the live excerpt and
  the S4 replay.
- The offline figures above come from an approximate replay script outside
  the repository. They are re-computed with the exact variant in Phase A and
  any difference is reported before Phase B.

### D3 — Measuring sets (owner-validated before any simulation)

- **Held-out v4 sections:**
  `ai-engine/evaluations/scenarios/story-0279-adr-section-gold-v4/manifest.json`,
  13 pairs, SHA-256 `a8c4a35d…`.
- **Held-out v5:**
  `ai-engine/evaluations/scenarios/story-0279-adr-excerpt-heldout-v5/manifest.json`,
  16 questions, SHA-256 `5be870e1…`.
  - The live run at `8c3fdc2e` gave 16 captures and 17 embeddings, all
    HTTP 200 (one resend after a capture-directory permission error).
  - Z02 and Z03 were sent in parallel instead of sequentially.

### D4 — Phase B decision rule (fixed before the run)

Phase B replays frozen, held-out v2, held-out v3, held-out v4 and held-out v5
at the merge revision: 85 questions, about 85 query embeddings, Gemini Free
tier.

The Story is accepted when all hold:

- held-out v5 sections with S4 live ≥ D1 replay + 2 pairs;
- diagnosis sets (38 pairs) ≥ D1 replay, with V05 and T13 still delivered;
- held-out v4 sections ≥ D1 replay;
- held-out v2 sections = 1.0;
- admission unchanged against the Story 0278 run (frozen 0.944 / 1.0 / 0.5,
  held-out v2 1.0); excerpts do not change admission;
- 0 replay mismatches.

Otherwise the report records the values and the Story returns to the owner
without tuning in the same run.

## Phase A implementation record

Phase A was authorized by the owner on 2026-12-03.

- **DevLog preflight (Phase A).**
  - Task `eb03e54f-…`, confidence LOW. No constraint found; it named the
    existing `AdrExcerptBuilderTest` cases to preserve.
  - The first call with `storyId` failed ("no execution identity"); one retry
    without `storyId` succeeded.
- **D1.**
  - `AdrExcerptBuilder`:
    - new overload `build(…, nearTieDistance)`; the 4-argument method
      delegates with `DISABLED_NEAR_TIE = -1.0`, i.e. Story 0277 D1;
    - helper `bestChunkFirst`: chunk 0 is a valid hit but not the best valid
      one, and `distance(0) − distance(best) > threshold`;
    - helper `bestFirstExcerpt`: header, then the other chunks in rank order
      with the Story 0276 separator reservation; the remainder extends the
      opening range up to the end of chunk 0, never into an admitted range;
      ordinal 0 is listed only when the opening range passes the header.
  - `DocumentBodyCollector` passes
    `devlog.retrieval.adr-excerpt.near-tie-distance` (0.007).
  - Configuration: `application.properties`, Compose
    `RETRIEVAL_ADR_EXCERPT_NEAR_TIE_DISTANCE`, `ComposeRetrievalDefaultsTest`.
- **D2.**
  - `adr_sections.py`:
    - variant `S4`, with `best_chunk_first` and `best_first_ranges`
      mirroring the Java code;
    - chunk distances are read from the captures;
    - `replayMismatchesS4` compares the live excerpt with the S4 replay;
    - a markdown column was added.
  - Exact re-computation (the approximate script gave the same figures):

    | Set | D1 | R0 | S4 |
    |---|---|---|---|
    | Frozen | 0.529 | 0.529 | 0.529 |
    | Held-out v2 | 1.0 | 0.875 | 1.0 |
    | Held-out v3 | 0.462 | 0.692 | **0.769** |
    | Held-out v4 | 0.923 | 0.923 | 0.923 |
    | Held-out v5 | 0.312 | 0.562 | **0.562** |

    That is 27/38 on the diagnosis sets, as estimated.
- **Tests.**
  - `AdrExcerptBuilderTest`, 5 new tests:
    - best chunk first;
    - near-tie and exact-threshold cases equal to Story 0277;
    - chunk 0 first or absent unchanged;
    - negative threshold;
    - tight limit without prefix extension.
  - `ComposeRetrievalDefaultsTest`: new default.
  - `test_adr_sections_evaluation.py`, 5 new tests:
    - S4 replay rules;
    - S4 equals D1 when chunk 0 is first or absent;
    - v4 section gold lint;
    - v5 lint (new questions, late sections, no diagnosis ADR);
    - S4 replay on the v5 captures.
  - **Deviation.** `test_adr_retrieval_gold_set.py`, Story 0278 v4 lint: its
    "earlier sets" scan now ignores manifests from Story 0278 onwards. The
    Story 0279 section gold reuses the v4 questions and ADRs by design, so
    the test failed against it.
- **Verification (2026-12-03).** Suites were run one at a time with
  `MAVEN_OPTS=-Xmx768m`.
  - Focused: `AdrExcerptBuilderTest` 13, `DocumentBodyCollectorTest` 40,
    `ComposeRetrievalDefaultsTest` 2, all green.
  - Backend `verify`: 2,284 tests, 0 failures, 2 skipped (2,279 + 5).
  - MCP server: 190, 0 failures. The first attempt used `-am` and also re-ran
    the backend tests; it was interrupted by an agent session crash. It was
    re-run on its own after `install -DskipTests` of its dependencies.
  - AI Engine: 1,155 passed (1,150 + 5).

## Phase B run log

Phase B was authorized by the owner on 2026-12-03.

- **Deployment.**
  - `main` at `c7d048d4` (PR #282) was built as
    `devlog-ai-backend:story0279-c7d048d4`.
  - Before the run: a verified `pg_dump` (`devlog_ai-pre-0279b-*.dump`,
    60 tables, 0 errors) and an env diff limited to the image and capture.
  - Capture was on in the overlay only, written to a mode-777 directory.
- **Coverage.** `COMPLETE` at `c7d048d4` (85/85 documents, 244 chunks).
  Every question was pinned to that revision.
- **Run.**
  - 85 questions were sent one at a time: frozen 24, held-out v2 12,
    held-out v3 13, held-out v4 20, held-out v5 16.
  - 85 captures, each question exactly once, none with ADR warnings.
  - 85 query embeddings, all HTTP 200.
- **Results.** Report:
  [story-0279-adr-excerpt-best-chunk-first-report.md](../../evaluation/story-0279-adr-excerpt-best-chunk-first-report.md).

  | Set | S4 live | D1 replay |
  |---|---|---|
  | Diagnosis (38 pairs) | 27 | 23 |
  | Held-out v4 sections (13) | 12 | 12 |
  | Held-out v5 (16) | 9 | 5 |

  - Held-out v2 is 1.0, and V05 and T13 are still delivered.
  - Admission is identical to the Story 0278 run.
  - 0 S4 replay mismatches.
- **D4 met.** Story accepted by the owner on 2026-12-03.
- **After the run.**
  - Capture was turned off; the backend was redeployed with the same image
    and S4 live.
  - Coverage `COMPLETE` (85/85, 244 chunks).
  - Quota `AVAILABLE`, with no manual resume required.

## Acceptance criteria

1. With chunk 0 the second hit and a gap above the threshold, the best chunk
   is served first after the header (test).
2. With a gap at or below the threshold, the Story 0277 D1 excerpt is
   produced exactly (test).
3. With chunk 0 absent or the best hit, behaviour is unchanged (existing
   tests stay green).
4. A negative threshold restores Story 0277 D1 (test).
5. Property and Compose variable with default 0.007;
   `ComposeRetrievalDefaultsTest`.
6. The `adr_sections` S4 variant mirrors Java, checked by a fixture test on
   the Story 0278 and v5 captures.
7. Full backend, MCP and AI Engine suites pass, run one at a time.
8. Phase B report with the D4 verdict.

## Non-goals

- Changing chunk size, `K` (hits per ADR) or the chunker version.
- Changing the fair share, admission or fusion.
- Z10-type misses: an ADR not found by the semantic channel is an admission
  issue.
- The R3 equal split (rule S1 measured worse: 23 / 12 / 6).

## Open questions for the owner

- **Q1** Is the near-tie threshold 0.007 acceptable as the default, knowing
  it is supported by 2 diagnosis pairs only? Recommended: yes, with the
  negative value as a kill switch.
- **Q2** Is the Phase B scope (85 questions) acceptable, or should it be
  limited to v5 + v2 + diagnosis (about 65)?
