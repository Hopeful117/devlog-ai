# Story 0272 — ADR Hybrid Retrieval Evaluation Report (run 1)

**Date:** 2026-12-02. **Revision:** `8d222f4cf70c08a00681c786ac0f8a809eebd266`.
**Vector space:** `vs1:gemini:models/gemini-embedding-2:1536:cosine:asymmetric-search-text-v1`
(85 ADRs, 244 chunks, coverage `COMPLETE`). **Gold set:**
`story-0272-adr-retrieval-v1`, owner-validated, SHA-256 `9df6359a…`.
**Provider calls:** 24 query embeddings (all HTTP 200, Gemini Free tier),
quota `AVAILABLE` before and after.

Reproduce: `cd ai-engine && python -m evaluations.adr_retrieval --captures
evaluations/captures/story-0272-run1 --revision 8d222f4cf70c08a00681c786ac0f8a809eebd266`.
Full result: `ai-engine/evaluations/results/story-0272-adr-retrieval-run1.json`.

## Results (admission cap 5)

| Class | Condition | Recall@5 | MRR | Noise | False positives |
|---|---|---|---|---|---|
| PARAPHRASE (12) | LEXICAL | 0.375 | 0.215 | 0.917 | — |
| PARAPHRASE | SEMANTIC | **0.944** | **0.958** | 0.750 | — |
| PARAPHRASE | HYBRID | 0.292 | 0.292 | 0.792 | — |
| KEYWORD (8) | LEXICAL | 1.000 | 0.875 | 0.800 | — |
| KEYWORD | SEMANTIC | 1.000 | 1.000 | 0.800 | — |
| KEYWORD | HYBRID | 1.000 | 1.000 | 0.344 | — |
| NEGATIVE (4) | LEXICAL | — | — | — | 1.00 |
| NEGATIVE | SEMANTIC | — | — | — | 0.25 |
| NEGATIVE | HYBRID | — | — | — | 1.00 |

- Paraphrase questions, first result correct: semantic **11/12**, lexical
  1/12, hybrid 3/12.
- Cosine distance of expected ADRs in the semantic list: mean **0.278**
  (0.135–0.385); unexpected ADRs: mean 0.341 (0.213–0.398). Negative questions:
  3 of 4 return no semantic hit within 0.4.
- Query-to-context latency per request: mean 342 ms (3–1,268 ms).

## Pre-registered verdict

Applying the D4 rule (HYBRID vs LEXICAL on paraphrases):

- paraphrase recall gain **−8.3 points**, noise rise −12.5 points, keyword
  recall drop 0 → **`LEXICAL_SUFFICIENT`**.

## Reading the result (agent analysis, not a verdict)

The rule compares HYBRID with LEXICAL and assumed the fused result would be at
least as good as each channel. **The data contradict that assumption:** the
semantic channel alone is far better than lexical on paraphrases (0.94 vs
0.38 recall@5), yet the hybrid result is worse than both. In 8 of 12
paraphrase questions (P01, P03, P04, P05, P06, P07, P08, P12) the semantic top
5 contained an expected ADR and the hybrid admitted none.

Two composition causes, verified on the captures:

1. **Lexical discovery ranks the whole corpus.** It returned all 85 ADRs for
   every question, so every semantic hit also has a lexical rank. With RRF
   k=60 the fused scores are compressed (86–94 in P01) and weak lexical top
   ranks stay ahead of strong semantic ranks. An offline recomputation of the
   RRF from the captured lists reproduces the production order on 21 of 21
   questions with semantic hits: the code is correct; the inputs make the
   fusion lexical-dominated.
2. **Only 1–2 ADR bodies are admitted.** The document budget (12,000
   characters total, 4,000 per document) admitted 1 ADR in 6 questions, 2 in
   13 and 4 in 1, not the 5-document cap. A one- or two-slot admission keeps
   only the very top of a lexical-dominated fusion.

So the measured problem is **composition** (fusion inputs and admission
budget), not retrieval quality: the case Story 0206 called
`COMPOSITION_BOTTLENECK`, which the Story 0272 rule did not include as an
outcome.

## Limits

- 24 questions, one corpus (85 ADRs), one embedding model, one run (no
  repeat). A signal, not a statistical proof.
- The gold set was drafted by the agent and validated by the owner; P04's
  expected ADR (ADR-080) is debatable (quota rules live mostly in Stories).
- The evaluation measures ADR discovery and admission only, not the quality
  of the answers built from the context.

## Options for a follow-up Story (owner decision)

- Restrict the lexical list before fusion (relevance threshold or top-N),
  so that RRF fuses two comparable candidate lists.
- Reserve admission slots or budget for ADRs found by the semantic channel,
  or raise the ADR body budget (bounded by ADR-079 context budgets).
- Re-run this evaluation (same gold set and harness, 24 calls) after the
  change to measure the effect.
