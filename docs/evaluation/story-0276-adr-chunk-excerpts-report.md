# Story 0276 — ADR Chunk-Aware Excerpts: Measuring Run Report

**Date:** 2026-12-03. **Revision (questions pinned, backend build):**
`0526f34ea35b59567448b17fbad6743d64d1b321` (merge of PR #276, Phase A).

## Protocol

The 24 frozen Story 0272 questions and the 12 Story 0275 held-out v2
questions were sent sequentially through
`get_engineering_context(question, revision=0526f34e)` and captured with
protocol `story-0272-adr-capture/v2`, which now carries the Story 0276 fields:

- semantic chunk hits;
- per-ADR shares;
- excerpt ranges.

They were evaluated offline:

```bash
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0276-run1-frozen --revision 0526f34ea35b59567448b17fbad6743d64d1b321
python -m evaluations.adr_retrieval --captures evaluations/captures/story-0276-run1-heldout-v2 --revision 0526f34ea35b59567448b17fbad6743d64d1b321 --gold evaluations/scenarios/story-0275-adr-retrieval-heldout-v2/manifest.json
python -m evaluations.adr_sections --captures evaluations/captures/story-0276-run1-frozen --captures evaluations/captures/story-0276-run1-heldout-v2 --adr-dir <checkout at 0526f34e>/docs/decisions
```

Settings:

- Compose budget unchanged: 5 documents, 20,000 characters per document,
  25,000 in total;
- lexical fusion depth 3, semantic floor 0.30;
- lexical coverage cut-off 0.5;
- ADR semantic channel on, project-wide semantic retrieval off;
- at most 2 chunk hits per ADR.

ADR coverage was `COMPLETE` at `0526f34e` (generation `10c9d359…`, 85/85
ADRs, 244 chunks, 0 indexing calls). **36 query embeddings, all HTTP 200**;
quota `AVAILABLE` before and after. The section gold set is
`story-0276-adr-section-gold-v1`, owner-validated (SHA-256 `9661ac42…`).

## Results

### Section delivered@5 (D5 primary metric)

| Corpus | Pairs | ADR admitted | Excerpt | Prefix (same captures) |
|---|---|---|---|---|
| Frozen P01–P12 | 17 | 15 | **0.471** | 0.294 |
| Held-out v2 V01–V08 | 8 | 8 | **0.875** | 1.0 |

The prefix baseline from the Story 0275 captures (frozen 0.294, held-out v2
1.0) is reproduced exactly by the prefix variant of this run.

- **Gained (frozen):**
  - P03, ADR-080 D13;
  - P09, ADR-077 Decision;
  - P10, ADR-080 D14.
- **Lost (held-out v2):** V05, ADR-052 (see analysis).

### Admission (unchanged by design)

| Metric | Story 0275 | Story 0276 |
|---|---|---|
| Frozen paraphrase hybrid recall@5 | 0.931 | 0.931 |
| Frozen keyword hybrid recall@5 | 1.0 | 1.0 |
| Frozen negative false positives | 0.5 | 0.5 |
| Held-out v2 paraphrase recall@5 | 1.0 | 1.0 |
| Held-out v2 negative false positives | 0.5 | 0.5 |

## D5 verdict (rule fixed before the run)

| Criterion | Threshold | Measured | Met |
|---|---|---|---|
| Frozen section delivered@5, excerpt vs prefix | ≥ prefix + 0.15 (0.444) | 0.471 | yes |
| Held-out v2 section delivered@5, excerpt vs prefix | ≥ prefix (1.0) | 0.875 | **no** |
| Frozen paraphrase hybrid recall@5 | ≥ 0.931 | 0.931 | yes |
| Frozen keyword hybrid recall@5 | = 1.0 | 1.0 | yes |
| Frozen negative false positives | ≤ 0.5 | 0.5 | yes |

**D5 not met.** The held-out v2 regression guard fails on one pair. Under
the pre-registered rule, the Story returns to the owner without tuning in
this run.

## Analysis (diagnosis only, nothing changed)

- **V05 regression (ADR-052, 12,922 characters).**
  - The two chunk hits are almost tied: chunk 2 at 0.2954, chunk 0 at
    0.2992.
  - The best hit is chunk 2 (the end of the file), so the excerpt replaced
    the prefix. The gold sections (§1 and §2, characters 2,432–3,392) were in
    the prefix and in chunk 0.
  - The rule "best hit is chunk 0, keep the prefix" does not cover a
    near-tie where chunk 0 is the second hit.
- **Missed gains where the best hit is chunk 0** (prefix kept by design):
  - P07, ADR-062 §5 at 6,154 and ADR-059 §3 at 5,633;
  - P11, ADR-051 §5 and §6 at 5,530.

  In each case the second hit is chunk 1, which holds the gold section just
  beyond the 5,000-character share.
- **Near miss on the share (P04, ADR-080).** The excerpt (range
  4,154–8,864) reaches the D7 heading at 8,570 but is cut by the share before
  the 500 body characters the metric requires (up to 9,099).
- **The semantic chunk is not the gold section:**
  - P05, ADR-063: chunk 11 matched, the gold is §2 and §7;
  - P12, ADR-068: chunk 4 matched, the gold is §3 and §5.

  The question matches another passage of the same ADR more closely than
  the expected section.
- **Lexical-only ADR:** P05, ADR-069 has no semantic hit and keeps the
  prefix (D2 non-goal).
- **Not admitted:** P02, ADR-020 (unchanged since Story 0274).

## Candidate follow-ups (for the owner; not evaluated in this run)

- **Treat chunk 0 as one hit among others.** When chunk 0 is a hit, keep the
  prefix up to the end of chunk 0 and use the rest of the share for the other
  hit, instead of choosing either the prefix or the excerpt. This targets
  V05, P07 and P11. It has to be measured on new questions, since these were
  used for the diagnosis.
- **Section-level chunk ranking:** a finer chunker version. This needs a new
  index generation (ADR-080 D14) and provider calls.

## Operational state

- **Live behaviour.** The backend runs `devlog-ai-backend:story0276-0526f34e`,
  which is `main`, with capture off. Excerpt admission is **active** (Phase A
  has no feature flag), so the behaviour measured above is live.
- **Owner decisions:**
  - keep excerpts (net gain on long ADRs: frozen +0.18);
  - revert Phase A;
  - or add a switch before a follow-up Story.

## Artifacts

- `ai-engine/evaluations/captures/story-0276-run1-frozen/` (24),
  `story-0276-run1-heldout-v2/` (12): reduced captures with no response
  text.
- `ai-engine/evaluations/results/story-0276-adr-retrieval-run1-frozen.json`,
  `…-heldout-v2.json`, `story-0276-adr-sections-run1.json` (ADR SHA-256
  recorded).
