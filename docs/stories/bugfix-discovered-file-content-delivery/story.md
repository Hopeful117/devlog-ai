# Bugfix — Files DevLog discovers itself are delivered without their content

## Status

Accepted by the human on 2026-12-25 and merged into `main` as `c6ad993d`
([PR 481](https://github.com/Hopeful117/devlog-ai/pull/481)). The known
limitations below were part of the accepted result.

This is a corrective Story of the
[Agent Response Reliability Epic](../../epics/agent-response-reliability/epic.md).
It has no Story number and no DevLog registry entry; allocating one is a human
decision. The human authorized the implementation and the merge on 2026-12-25.
This document was written after the merge.

## Problem

On 2026-12-25, one Story Agent run on the installed DevLog, at revision
`bf7121a3`, asked which source is authoritative when a Story's document and the
registry disagree on its status. The request named no file (AI task
`12947606-2af9-48ca-9f0c-ab0fa6bb3af9`).

DevLog selected 16 source and test files, including the Story synchronization
service. All 16 were `SKIPPED` with `CONTENT_CHARACTER_LIMIT`, even a 253-byte
enum. The run used 6,825 of its 12,000 tokens. The agent correctly abstained:
`NOT_ESTABLISHED`, confidence `LOW`.

An agent that does not already know which files to name therefore received a list
of paths and had to rediscover the answer in the repository.

## Cause

Preloaded ADR bodies fill the 12,000-character ceiling before the discovered
files are read. These ADRs ranked lower, so they were shortened to small passages
only after every code file had been refused. The refused files were not tried again.

Stories [0282](../0282-targeted-and-traceable-evidence-delivery/story.md) and
[0283](../0283-question-driven-evidence-discovery/story.md) already protect files
named in the request. Files found by question-driven discovery were not covered.

## Correction

When a question names no exact file, `SelectedFileContentEnricher` gives the
refused discovered files one more opportunity after the documents have been
shortened. It keeps the existing order: one unit for each file first, then
complementary units. Warnings are recomputed, so a recovered loss is no longer
reported.

Budgets, ranking, selection, contracts, trust tiers and the path for named files
do not change.

## Acceptance criteria

1. With three preloaded ADRs and no named file, discovered files receive content.
2. A discovered file is not refused for lack of characters when the freed room is
   sufficient.
3. The ceilings stay at 12,000 tokens, 12,000 characters and 6 files.
4. Named files keep their priority, and useful ADR passages are kept.
5. Each remaining omission has its exact reason, and no recovered loss is reported.

## Evidence

- `discoveredFilesReuseTheRoomFreedByShortenedPreloadedDocuments` failed with
  `CONTENT_CHARACTER_LIMIT` before the correction and passes with it. It covers
  criteria 1, 2, 3 and 5, and the ADR passages of criterion 4.
- `exactTargetsHaveFirstOpportunityAndReportTheResourceThatStoppedDelivery`, an
  existing test, covers named files and still passes.
- Backend `clean verify`: 2,515 tests, 0 failures, 5 skipped. The checks required
  by PR 481 passed.

## Known limitations

- The effect on a real agent answer is not demonstrated. No live run was made
  with the correction.
- At most six files receive content, and ADR passages use some of these places. A
  decisive file with a low rank can still be omitted. In the observed run, the
  synchronization service ranked 12th, so that question may remain unanswered.
- The room available for passages is still computed at the start. Room freed
  beyond that amount is not used for them.
- Semantic ADR discovery was unavailable in the observed run
  (`COVERAGE_NOT_COMPLETE`). This correction does not change that.
- The retained installation does not have this change until a later grouped update.
