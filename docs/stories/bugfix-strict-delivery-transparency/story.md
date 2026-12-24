# Bugfix — Strict documentary lookups do not say which requested documents were left out

## Status

Accepted by the human on 2026-12-24 and merged into `main` as `3b374f18`
([PR 460](https://github.com/Hopeful117/devlog-ai/pull/460)). The known
limitations below were part of the accepted result.

This is a corrective Story of the
[Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).
It has no Story number and no DevLog registry entry; allocating one is a human
decision. Implementation was authorized by the human on 2026-12-24.

## Problem

`get_documentary_engineering_context` limits its response to 25,000 characters.
When a proof does not fit, it is dropped and only counted. The response gives
`omittedCount` and a generic reason, never the proof or the requested file.
An agent that asked for two ADRs and received one cannot tell whether the other
was too large, unusable, or absent from Core's projection.

## Scope

Transport delivery in `mcp-server` only. Core selection, ranking, budgets,
digest, contracts, authorization and provider use do not change. ADR-088 already
requires MCP to report projection omissions and delivery separately from Core
selection, and Story 0286 AC-11 requires omitted evidence identities to be
accounted for. This correction applies those decisions.

## Response contract

All existing fields keep their names and meanings. `delivery` gains:

| Field | Content |
|---|---|
| `requestedFiles[]` | One entry per distinct requested file, in request order: `path`, `outcome`, `projectedCount`, `returnedCount`, `reasons`. |
| `omittedEvidence[]` | Projected proofs that were not returned: `reference`, `originatingFile`, `reason`. Proofs of requested files come first, then Core order. |
| `report` | `coverage` (`EXHAUSTIVE` or `NOT_EXHAUSTIVE`), `unlistedRequestedFileCount`, `unlistedOmittedEvidenceCount`, `wholeDocumentDelivery`. |

Outcomes:

| Outcome | Meaning |
|---|---|
| `REPRESENTED` | Text from the document was returned and no loss was observed. |
| `PARTIALLY_REPRESENTED` | Something was returned, with a known gap given in `reasons`. |
| `OMITTED` | Core projected proof for the file, but none was returned. |
| `NOT_IN_CORE_PROJECTION` | No proof for this path was received from Core. This does not say whether the file exists, was rejected or is authorized. |

Reasons:

| Reason | Meaning | Makes the file partial |
|---|---|---|
| `CORE_CONTENT_TRUNCATED` | Core marked the returned content as truncated. | Yes |
| `DOCUMENT_TEXT_NOT_DELIVERED` | Only metadata or symbols were returned. | Yes |
| `DIRECTORY_COVERAGE_NOT_ESTABLISHED` | The request named a directory; other files in it may exist. | Yes |
| `PROOF_EXCEEDS_REMAINING_TRANSPORT_LIMIT` | A usable proof did not fit. | Yes |
| `INSUFFICIENT_PROOF_CONTENT` | A projected proof lacked usable content or qualifications. | Yes, unless Core marked it `DUPLICATE_CANONICAL_CONTENT` |
| `OPTIONAL_PROOF_ENRICHMENT_OMITTED` | Symbols were dropped to keep the passage. | No |

Rules:

- `report.wholeDocumentDelivery` is always `NOT_ESTABLISHED`. Core reports
  content as `COMPLETE` when it finished reading the file, even if it projected
  only some passages, so MCP cannot prove that a whole document was delivered.
- Only the structured `files` argument is tracked. Names inside `intent` or
  `question` are not extracted.
- Paths are compared after trimming, converting `\` to `/`, and removing a
  leading `./` or trailing `/`. Equivalent paths are reported once, with the
  caller's first spelling. A path matches a file exactly or as a parent directory.
- The per-file summary is limited to about 6,000 characters. The omission
  inventory uses only the space left after evidence selection.
- If the mandatory envelope does not fit with the per-file summary, the summary
  is dropped and counted as unlisted. Anything unlisted makes the report
  `NOT_EXHAUSTIVE`.
- Error responses do not contain a delivery report.

## Acceptance criteria

1. Every requested file has a listed outcome or is counted as unlisted.
2. An oversized proof is named, and a later proof that fits is still delivered.
3. Size omission, insufficient content and absence from the projection are distinct.
4. Several proofs of one file are aggregated without hiding a lost one.
5. The response is valid JSON of at most 25,000 UTF-16 units, including the report.
6. Existing counters, reasons, order, digest, revision and trust are unchanged.
7. Nothing outside the authorized projection is disclosed, apart from the
   caller's own requested path.

## Known limitations

- The per-file summary uses part of the 25,000 characters, so a nearly full
  response can return slightly less evidence than before.
- A client that rejects unknown `delivery` fields would need an update. None is
  known in this repository.
- The retained installation does not have this change until a later grouped update.
