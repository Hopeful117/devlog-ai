# Bugfix — The relevance measured by discovery is lost before content is delivered

## Status

Accepted by the human on 2026-12-25 and merged into `main` as `753264bd`
([PR 483](https://github.com/Hopeful117/devlog-ai/pull/483)). The human had
authorized the complete correction, including its deviation from the Story 0283
plan described below. The known limitations were part of the accepted result.

This is a corrective Story of the
[Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).
It has no Story number and no DevLog registry entry; allocating one is a human
decision. It follows the
[discovered-file delivery correction](../bugfix-discovered-file-content-delivery/story.md),
whose known limitations named this case.

## Problem

In the Story Agent run of 2026-12-25 (AI task
`12947606-2af9-48ca-9f0c-ab0fa6bb3af9`), the file that answers the question, the
Story synchronization service, ranked 12th for content. At most six files
receive content, and ADR passages used three of these places.

## Cause

Question-driven discovery reads file contents and gives each match a score. The
service scored 86, second among source files. Only the label `LEXICAL_MATCH` was
kept, so the score was lost before ranking and content allocation:

- The ranker compared question words with the file's kind, summary and path only.
  Nine files tied at the same score, mostly separated by reference order.
- Content allocation put the number of newly covered words first. Words split at
  accents counted: `diff`, from the French "diffère", moved a commit-diff test up
  to fifth place.

## Correction

1. Discovery keeps its score in the existing `questionDiscovery` metadata, for
   example `LEXICAL:86`.
2. The ranker uses the score as a floor for semantic relevance, as it already
   does with `requestedScopeRelevance` for requested files.
3. Content allocation orders discovered files by this score before word coverage.

A file named in the request keeps its own priority and does not receive the
score. Requests without a question do not change. Ranking weights, budgets, trust
tiers and wire schemas do not change.

## Deviation from Story 0283

The accepted [Story 0283 plan](../0283-question-driven-evidence-discovery/implementation-plan.md)
kept the current ranker (section 2, step 3) and allowed "no new scores" in
allocation (D1). This correction changes both points for discovered files: the
ranker and the allocation now read a score that discovery already computed. No
new score is calculated.

The rest of the plan still applies, including the priority of named files, the
shared ceilings and [ADR-086](../../decisions/ADR-086.md): discovery nominates,
and Core still controls selection and admission.

## Acceptance criteria

1. A file whose content best matches the question is delivered before files that
   share only incidental words with it.
2. The ceilings stay at 12,000 tokens, 12,000 characters and 6 files.
3. Named files keep their priority. ADRs and validated knowledge keep their
   reserved places.
4. Requests without a question behave as before.
5. No rule depends on a particular file, Story or question.
6. The evidence displaced by the new selection is reported.

## Evidence

- `QuestionDiscoveryRelevanceDeliveryTest` runs the real collector, ranker,
  selector and enricher on a neutral fixture. Its main test failed before the
  correction and passes with it.
- A temporary provider-free probe reproduced the 16 selected files and the 12th
  rank. With the correction, the service ranks 3rd and its synchronization method
  is delivered. Over eight questions with targets fixed in advance, six targets
  were delivered instead of three, and none was lost. The other candidates were
  partly synthetic, so this is a check, not a quality measurement.
- Backend `verify`: 2,519 tests, 0 failures, 5 skipped.
- `Story0282PassageDeliveryIntegrationTest`, skipped by the normal suite, passes
  with the mock provider. The request measures 196,716 bytes for a limit of
  196,726.

## Known limitations

- More code and test files are selected, and they displace other evidence. For the
  observed question, commits fall from 12 to 4. Depending on the question, module
  summaries, diffs and test files were also displaced. No ADR, decision, insight,
  Story or fact was. A purely historical question could lose useful commits.
  **Correction, 2026-12-26:** this is not always true. In the real run
  `df35d302-6935-4d96-85ef-0f8e3721c542`, three ADR documents selected before the
  correction were displaced, and commits fell from 12 to 7.
- Two of the eight targets are still missed: one is not discovered, the other
  ranks fourth for three places.
- Words are still split at accents in ranking and allocation.
- The effect on a real agent answer is not demonstrated.
- The retained installation does not have this change until a later grouped update.
