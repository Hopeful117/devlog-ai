# Story 0259 — Implementation Plan

## Status

**APPROVED FOR IMPLEMENTATION — 2026-11-28. HUMAN ACCEPTANCE PENDING.**

## Planned Changes

1. Extend the native evaluation evidence representation with pinned source
   revision and obtained line-range provenance, keeping these evaluation-only.
   The human clarified on 2026-11-28 that the evidence digest covers the entire
   content returned by the tool; do not add a digest per cited range.
2. Resolve Q1 citation references only against authorized canonical source
   paths and successful tool results. Validate structured locator agreement,
   request/result range metadata consistency, returned-content line count,
   range containment, excerpt containment, revision identity, and the
   full-obtained-content digest. Verify the digest before deterministic range
   extraction.
3. Preserve independent semantic evaluation and the existing treatment
   contract; do not pass evaluation-only source identity into provider input.
4. Ensure immutable raw observations contain enough evidence provenance for
   replay; reject or leave unevaluated any observation whose provenance is
   missing or ambiguous.
5. Add positive and negative provider-free tests and verify the Q1 B binding
   and native V4 replay.

## Sequence

1. Confirm source/result line-range shape against tool adapters and fixtures.
2. Implement resolver with fail-closed reason codes.
3. Add focused unit tests, including obtained-range, alias/reference, revision,
   full-content digest, range-metadata and excerpt attacks.
4. Validate Q1 B binding and replay from immutable raw artifacts.
5. Run full comparative V4 tests and hash-check frozen manifest/oracle.
6. Review the complete diff and report any historical artifacts that cannot
   be replayed due to missing provenance without rewriting them.

## Validation

```bash
PYTHONPATH=ai-engine ai-engine/.venv/bin/python -m pytest -q \
  ai-engine/tests/test_comparative_baseline_v4.py \
  ai-engine/tests/test_devlog_ai_q1_b_binding.py
git diff --check
```

The broader AI Engine test suite and Q1 provider-free simulation should run
after approval. No external provider/network access is authorized.

The clarification regressions cover: valid full-content digest and citation;
altered returned content with unchanged digest; absent/invalid digest; excerpt
outside the cited range; falsified/incoherent range metadata; and deterministic
replay from raw evidence. No per-range digest is required.

## Risks and Stop Conditions

- Do not infer obtained ranges from answer citations.
- Do not use runtime revision as source revision.
- Do not widen the oracle-authorized evidence set or fetch source during
  post-hoc evaluation.
- Do not mutate frozen manifests/oracles or reclassify historical results.
- Stop if successful tool results lack sufficient raw provenance for
  deterministic grounding and replay; request an explicit contract decision
  rather than reconstructing evidence.

## Approval Gate

Human approval of this exact Story, Repository Analysis and Implementation
Plan was granted on 2026-11-28. The already-present resolver diff is authorized
as partial implementation and may be finalized within this plan. No
Core/MCP/provider/live changes, historical reclassification or acceptance is
authorized.
