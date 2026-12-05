# Implementation Report — Evidence Delivery Budget Coordination Hotfix

## Scope

This report records a narrow correction to coordinate
`DocumentBodyCollector`'s preloaded document bodies with
`SelectedFileContentEnricher`'s question-targeted passage reservation. It does
not change Story 0282's acceptance criteria, status, or human acceptance state.

## Incident and Correction

Preloaded generic document bodies could consume the existing character ceiling
before the targeted passage was located. The token reserve was recoverable, but
the already-admitted characters were not, so a useful targeted passage could be
omitted even when the passage locator found it.

The enricher now derives the passage character capacity from the existing token
budget using the existing four-characters-per-token estimator, then
deterministically reallocates already selected generic bodies within the
unchanged character ceiling. Unused capacity remains available to general
content. Truncation, reallocation, and reserved/general capacity accounting are
reported; complementary selected evidence is retained when it fits.

## Validation and Limits

A provider-free composition test exercises the real document collector,
selector, and enricher. The test reproduced the missing targeted passage before
the correction and verifies its admission and the final character/token bounds
afterward. The focused collector, selector, passage locator, enricher, and
Story 0282 mock-boundary tests passed.

This establishes composition and serialized mock-boundary behavior only.
Live effectiveness of targeted delivery remains unproven; passage delivery is
not evidence of model use or semantic improvement. Input-token measurement
remains an estimate, and no complete economic validation was performed.
The read-only DevLog Story lookup confirms Story 0282 is `COMPLETED`; AC-9
remains `PARTIALLY_DEMONSTRATED`; Story 0280 remains `INCONCLUSIVE`. The
repository's `story.md` still says `IN_PROGRESS`, a documentation discrepancy
left unchanged here to avoid a lifecycle edit.
