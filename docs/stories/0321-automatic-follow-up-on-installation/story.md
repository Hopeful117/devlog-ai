# Story 0321 — Automatic Follow-Up on the Kept Installation

## Status

**DESIGN VALIDATED by the human project owner on 2026-12-29**, with D1 to D4 accepted as proposed. A1 (publication) and
A2 (update) were given the same day and are done: see the
[update report](../../investigations/mise-a-jour-v115-ops-41.md). A3 (activation) was given
the same day for the nine active repositories other than `test-ee-validation`. That obsolete project was removed through
[Story 0322](../0322-project-administration-from-claude/story.md), then the detector was enabled at 15:10 (Paris): see the
[second report](../../investigations/mise-a-jour-v116-ops-42.md). The seven-day trial is running. Not registered in DevLog.

- **Epic:** [Mémoire toujours à jour](../../epics/living-project-memory/epic.md), Story S4, defect P5.
- **Architecture:** [ADR-062](../../decisions/ADR-062.md) and [ADR-080](../../decisions/ADR-080.md), unchanged.
- **Depends on:** Stories [0318](../0318-explicit-import-catch-up/story.md),
  [0319](../0319-visible-failures-bounded-retry/story.md) and [0320](../0320-one-freshness-state/story.md), accepted.
- **Base revision:** `aef475dd` (`origin/main`).
- **DevLog preflight:** `DEVLOG_CONTEXT_ERROR`. No DevLog tool is available in this session. The state of the installation
  comes from its [last report](../../investigations/mise-a-jour-v114-ops-40.md). It was not read again.

## Objective

After a merge in `main`, the kept installation catches up alone, and its owner no longer repairs anything by hand.

## Problem

The installation runs source `40cd6048`, before the epic. The detector is off (`REPOSITORY_OBSERVATION_ENABLED=false`).
So nothing moves until someone acts, and Stories 0318 to 0320 have no effect there yet.

Turning it on today would be wrong: the installed version recreates a failed import at each pass, without limit (P3).

## Design

No application code is expected. The setting already exists, is read from the installation's `.env`, and defaults to an
observation every 5 minutes. The work is one update, one setting and one measured trial. Each operation has its own
agreement.

| Step | What happens | Agreement |
|---|---|---|
| 1. Publish | A development candidate from `main`, then the operations manager after ops-40, which must know it. Local and disposable rehearsals first | **A1** |
| 2. Update | Verified backup, then V114 to V115. The detector stays off. Core and the AI Engine move together | **A2** |
| 3. Check | The four revisions and `behind` agree between the interface and an agent. Row counts are unchanged. Nothing was sent to the provider | — |
| 4. Enable | The list of repositories is confirmed (see D1), the setting becomes `true`, and Core alone restarts | **A3** |
| 5. Observe | Seven days of normal use, with the measures below | — |

The [previous procedure](../../investigations/mise-a-jour-groupee-reponses-agent-plan.md) applies to steps 1 and 2. The
update command is started by the owner. DevLog is unavailable during part of it. The last two updates took 8 and
11 minutes when measured.

### What enabling sends

The detector follows **every active Git repository of every project**, not only `devlog-ai`. When ADR indexing is on, a
completed import starts the ADR index of that repository, **even if it never had one**. The changed ADR extracts then go
to the embedding provider, within the existing budgets, quota and content guard. Stories are never sent.

So the active repositories are listed before A3, with their number of ADRs and whether they already have an index.

### Stopping

Setting the value back to `false` and restarting Core stops the follow-up at once. Data, index and imports stay valid.
It is done without asking if provider calls exceed the agreed scope, or if an import repeats without its delays.
After step 2, going back to V114 means restoring the backup in a new destination, and losing what was recorded since.

## Measures

| Epic criterion | How it is checked |
|---|---|
| 1. Caught up within 30 minutes | Three real merges that change an ADR. For each: merge time, then the time when the repository, imported and indexed revisions match |
| 2. Passing failures repair themselves, lasting ones stop | On a disposable installation: the repository is made unreachable, then reachable again, and a rewritten history is presented. Never on the kept installation |
| 3. Nothing late is shown as up to date | Agent answer and interface compared before, during and after one of the three merges |
| 4. No sending outside the accepted scope | Indexed documents and provider calls listed by repository: ADRs only, agreed repositories only |

The result goes in one investigation document. Merges are ordinary work; none is made up for the measure.

## Decisions accepted on 2026-12-29

1. **D1 — Followed repositories.** *Accepted:* enable only once you have confirmed the list of active repositories. The
   ones whose ADRs must not leave the machine are deactivated first. If you want a repository followed but never
   indexed, that needs a new setting, so a separate Story before A3.
2. **D2 — Frequency.** *Accepted:* keep 5 minutes. One observation is a light read of the remote head. It copies nothing.
3. **D3 — Trial length.** *Accepted:* seven days, extended until three real ADR changes have been measured.
4. **D4 — End of the trial.** *Accepted:* if the four criteria are met, the detector stays on and you decide whether to
   close the epic. Otherwise it is switched off and the cause is reported.

## Acceptance Criteria

1. The published version and its manager pass their existing checks and a complete rehearsal before A2.
2. After the update, the schema is V115, services are healthy, data counts are unchanged and no provider call was made.
3. The detector is enabled only after A3 and only with the confirmed list of repositories.
4. The four measures above are met and recorded with dates and revisions.
5. No analysis, AI task, proposal or trusted knowledge is created by the follow-up.
6. Switching the detector off is tried once and stops new observations.
7. A restart of Core keeps the setting, and the follow-up resumes alone.

## Risks

- **First indexes at once.** Several repositories without an index would be sent together. The list before A3 shows it,
  and the quota suspends the work rather than exceeding the provider's limit.
- **Access to a private repository.** It must work without a person. If not, the follow-up section says so.
- **More `STALE` answers after the update.** This is the accepted effect of Story 0320: an old analysis is now named.
- **A computer that is off.** DevLog catches up at the next start. The 30 minutes are counted while it is running.

## Out of Scope

Automatic analyses, Story semantic search, webhooks, notifications, a per-repository indexing setting, the DevLog registry
and the deferred Phase 10 obligations.

## Effort

**S** for the documents and checks, plus one update operation. Publishing and rehearsals took most of the previous one.
