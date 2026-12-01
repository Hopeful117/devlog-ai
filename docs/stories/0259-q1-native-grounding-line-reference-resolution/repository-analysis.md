# Story 0259 — Repository Analysis

## Status

**APPROVED — HUMAN APPROVAL RECORDED 2026-11-28; IMPLEMENTATION AUTHORIZED.**

## Findings

### Facts

1. The accepted Q1 oracle uses required evidence references with `#Lx-Ly`
   fragments, and the response citation contract represents the corresponding
   source and line range as a path reference plus a structured `LINE_RANGE`
   locator.
2. The V4 native evaluator's Q1 branch previously looked up the complete
   citation reference in a map keyed by canonical file path. A line-suffixed
   citation therefore did not resolve against the file-level tool result.
3. The former Q1 check searched the citation excerpt anywhere in the entire
   file result. It did not prove the answer's claimed line range had been
   obtained or that the excerpt was inside that range.
4. Native tool traces record the pinned `repositoryRevision` and the executed
   result. Successful read results carry the canonical file reference, content,
   and requested/default line range.
5. The Q1 B binding pins source access to the accepted Q1 revision. The runtime
   revision belongs to the historical V4 harness and is a separate identity.
6. The accepted Q1 manifest and oracle are separate frozen artifacts and
   should not be altered to accommodate the evaluator.
7. Story 0257 establishes revision-pinned range-resolution behavior and is
   accepted; this work must preserve rather than replace that behavior.
8. The human project owner clarified on 2026-11-28 that the evidence digest
   covers the complete content returned by the tool; a separate per-range
   digest is not required. Request/result range metadata, canonical path,
   revision, range containment, deterministic extraction, and excerpt
   containment remain independent checks.

### Supported Interpretation

The native evaluator has a demonstrated representation mismatch and a
completeness weakness. A narrow evaluator-side resolver can correct both using
existing tool evidence; it need not alter treatment behavior or access more
repository content.

### Unknown

- Whether every valid Q1 native tool result shape carries explicit source
  ranges or requires derivation from the validated request arguments.
- Whether all historical native observations contain enough provenance for
  deterministic replay. Missing historical provenance must remain a failure
  or not-evaluated condition, never be reconstructed from narrative reports.

## Proposed Direction

Add an evaluation-only Q1 resolver that maps authorized citation paths and line
locators to exact pinned, successful tool results. Verify the digest of the
complete obtained content before extracting the cited range. Cross-check
returned range metadata against the recorded read request and content line
count, then independently validate path, locator, range containment, excerpt,
authorization, and frozen source revision. Any ambiguity or missing raw
provenance fails closed. Do not add a range-specific digest or change the
manifest, oracle, question, or source treatment.

## Validation

Use provider-free fixtures and the existing Q1 B binding to exercise valid
citations and each failure boundary. Replay from raw artifacts. Compare
manifest/oracle hashes before and after. No provider, network, credentials, or
live benchmark call is required.

## Gate

The human approved this Analysis, Story 0259 and its Implementation Plan on
2026-11-28 and authorized provider-free implementation/finalization. The
historical Gate 4 causal contribution remains unknown; this authorization does
not permit rewriting or reclassifying historical artifacts.
