# Story 0260 — Follow-up Implementation Report

## Scope

Implemented only the approved side-effect correction. The lexical index,
ranking, five-document admission cap, budgets, Knowledge Floor, and selection
policies were not changed.

## Changes

- `DocumentBodyCollector` publishes `AdrDocumentProcessedEvent` only for
  relationship-eligible ADRs. Question-only ADR evidence remains available to
  the existing context pipeline without invoking the event-driven indexing
  listener. A document discovered through both routes retains relational
  eligibility and emits one event.
- `DocumentBodyCollectorTest` covers question-only, relation-only, and mixed
  discovery. The question-only test bridges the event publisher to the existing
  listener/indexing service and verifies no interaction with the embedding
  client or retrieval-document repository.
- `story.md` records this follow-up without changing the original acceptance
  criteria or declaring Story 0260 accepted.

## Story 0205 Compatibility

Relationship-eligible ADR events are preserved. This follow-up does not alter
the listener, queue, indexing service, or Story 0205 contract. The already
identified difference between the current direct ADR listener and Story 0205's
described queue path remains outside this correction.

## Validation

Command:

```bash
./backend/mvnw -pl backend -Dtest=DocumentBodyCollectorTest,AdrDocumentDiscoveryIndexTest,RetrievalIndexingEventListenerTest test -B
```

Result: **24 tests passed; 0 failures/errors.** The listener integration test
used its isolated Testcontainers PostgreSQL database. No project database,
real embedding provider, persistent project indexing, or vector retrieval was
used.

An earlier targeted run exposed Mockito strict-stubbing on the new negative
event assertion; the test was corrected and the complete focused command above
was rerun successfully.

## Quality Validation

- Affected surface: Java backend documentary collection and retrieval event
  boundary.
- Compile/build: passed as part of the focused Maven test command.
- Unit: passed (`DocumentBodyCollectorTest`, 16; `AdrDocumentDiscoveryIndexTest`,
  4).
- Integration: passed (`RetrievalIndexingEventListenerTest`, 4), using an
  ephemeral Testcontainers database.
- Representative outcome: passed for the three event-routing cases
  (question-only, relationship-only, mixed); question-only verifies zero
  embedding/retrieval repository interactions.
- Format/diff whitespace: `git diff --check` passed.
- Lint, SonarQube, static-analysis and coverage gate: no applicable
  repository-configured check was found for this focused change; not run.
- Full suite and live/provider validation: intentionally not run.

## Guarantee and Limitations

The tested guarantee is narrow: **question-only ADR discovery does not emit
`AdrDocumentProcessedEvent`, so that discovery path does not call
`RetrievalDocumentIndexingService` or `EmbeddingClient`.** Relationship-only
and mixed paths preserve their existing event behavior and may still invoke
indexing/embedding. This is not a global no-provider guarantee.

The cross-language lexical ranking limitation remains. No vector retrieval,
budget adjustment, or lexical heuristic was introduced.

## Documentation and Vault Outcome

- Documentation updated: Story 0260 follow-up note.
- Vault: not consulted during Repository Analysis; no vault action is proposed.

## Readiness

**READY FOR HUMAN REVIEW — Story 0260 remains open pending its separately
authorized product observation and human acceptance.**
