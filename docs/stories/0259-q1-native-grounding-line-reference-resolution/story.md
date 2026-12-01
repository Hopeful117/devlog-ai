# Story 0259 — Q1 Native Grounding Line-Reference Resolution

## Status

**ACCEPTED — 2026-11-28.**

The human explicitly approved this Story, its Repository Analysis and its
Implementation Plan, and authorized provider-free implementation/finalization
on 2026-11-28. On 2026-11-28 the human accepted the implementation, the
contract clarification below, and the completed local provider-free validation.
Acceptance is limited to this Story and does not accept or complete the Epic,
authorize live validation, or establish qualitative superiority of DevLog AI.

Local identity is `0259`; availability in the DevLog/global registry was not
verified because this mission forbids external network/provider calls.
Verify global availability before DevLog registration or remote integration.
The dependent migration V97's compatibility with migrations on other branches
must be checked before integration onto a newer branch; do not renumber it here.

## Epic

[Fiabiliser les réponses DevLog pour les agents](../../epics/agent-response-reliability/epic.md)

## Goal

Evaluate Q1 direct-investigator citations against exact authorized evidence
actually obtained from the pinned repository, including line locator,
repository revision, authorization, and excerpt integrity.

## Context

The accepted Q1 oracle cites authorized repository references using
`path#Lx-Ly`. The answer contract renders citations as `path:Lx-Ly`, while the
native tool ledger records the canonical file path, obtained content, and
source revision. The current evaluator performs exact citation-reference
lookup against a file-path key and therefore rejects valid line citations.
Conversely, it previously accepted a substring found anywhere in a file
without proving the cited line range was actually obtained.

Gate 4 recorded B with `groundingValid=FAIL` and `semanticCorrect=false`.
Its historical result remains unchanged; this Story adds no retroactive
reclassification.

## Scope

- Resolve only Q1 citation references that map to an authorized canonical file
  and a valid `LINE_RANGE` locator.
- Require exact agreement between any line suffix in the citation reference
  and the structured locator.
- Require the cited range to be contained within successfully obtained tool
  content, with known source revision matching the frozen Q1 repository
  revision.
- Verify the excerpt occurs within the resolved cited range and the captured
  evidence digest is valid.
- Preserve deterministic failure reasons for unauthorized, unresolved,
  out-of-range, unknown-revision, mismatched-revision, and excerpt failures.
- Ensure derived replay uses only immutable raw evidence and tool provenance.

## Out of Scope

- Changing the answer schema, question, manifest, accepted oracle, source scope,
  tool contract, budget, or treatment identity.
- Broadening authorized paths, accepting arbitrary aliases, fetching new source
  content during evaluation, or using repository state outside the pinned
  revision.
- Re-evaluating or reclassifying historical observations.
- Changing semantic scoring or treating grounding as semantic correctness.

## Acceptance Criteria

1. A citation resolves only through the exact authorized canonical file and
   observed tool result; a citation cannot establish its own evidence.
2. Structured locator and cited line suffix must agree when both are present.
3. The complete cited line range must be inside the obtained content range.
4. The evidence revision must match the frozen Q1 source revision; runtime
   revision is not used as a substitute.
5. The cited excerpt must be nonempty and occur within the resolved line range.
6. Evidence digest and authorization must pass independently.
7. Missing/ambiguous tool provenance fails closed.
8. Valid exact-range citations pass; mismatched locator, unobserved range,
   revision mismatch, unauthorized file, invalid digest, and excerpt outside
   the cited range fail.
9. Replay deterministically reproduces the grounding result from immutable raw
   artifact contents.
10. The frozen benchmark manifest and accepted oracle remain unchanged, and no
     historical `NOT_EVALUATED` observation is reclassified.

## Human Contract Clarification — 2026-11-28

The human project owner clarified that the evidence digest covers the complete
content actually returned by the successful tool result. A separate digest for
each cited line range is not required and must not be introduced without a
separately demonstrated need.

The full-content digest is verified before any line-range extraction. The
following checks remain independent and mandatory:

- unique successful delivered tool provenance and authorized canonical path;
- pinned source revision;
- returned range metadata agrees with the recorded `read_file` request and
  with the number of content lines actually returned;
- the cited range is entirely contained within that obtained range;
- deterministic extraction from the digest-verified returned content; and
- a nonempty cited excerpt occurs in the extracted range.

Inconsistent or falsified range metadata must fail closed and cannot relocate
otherwise valid content to a different source line. This clarification resolves
the independent-review question about digest scope; it does not establish the
reviewer's proposed per-range digest as a Story requirement.

## Required Validation

- Focused Q1 grounding tests for positive and negative provenance cases.
- Q1 B provider-free binding/integration tests.
- Full comparative V4 provider-free suite and Q1 replay verification.
- Positive valid-digest citation; altered content with unchanged digest;
  missing/invalid digest; excerpt outside the cited range; falsified or
  incoherent range metadata; deterministic replay from raw evidence.
- Static diff check and manifest/oracle hash invariance verification.

## Human Gates

Story, Repository Analysis and Implementation Plan were explicitly approved,
and implementation/finalization was authorized provider-free on 2026-11-28.
Human acceptance was recorded on 2026-11-28. The Gate 4 causal contribution of
the old resolver remains unestablished; no historical result is reclassified.

## Dependencies

- Story 0237 — A/B/C Harness Validity.
- Story 0257 — Revision-Pinned Evidence Range Resolution (accepted; preserve
  its behavior and boundaries).
